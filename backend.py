#!/usr/bin/env python3
"""
Repair Rating backend — clean version with comparative scoring.
"""
from flask import Flask, request, jsonify
from flask_cors import CORS
from hashlib import sha256
import json
from threading import Lock
import os
import re
from shutil import which
from pathlib import Path
from datetime import datetime

app = Flask(__name__)
CORS(app)

try:
    import pytesseract
    from PIL import Image, ImageOps
except ImportError:
    pytesseract = None


def ocr_available():
    return pytesseract is not None and which("tesseract") is not None

HISTORY_FILE = Path("/tmp/scan_history.json")
HISTORY_LOCK = Lock()

def load_history():
    if HISTORY_FILE.exists():
        try:
            return json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        except Exception:
            return []
    return []

def store_scan(scan):
    with HISTORY_LOCK:
        history = [scan, *SCAN_HISTORY[:499]]
        temporary = HISTORY_FILE.with_suffix(".tmp")
        temporary.write_text(json.dumps(history, indent=2), encoding="utf-8")
        temporary.replace(HISTORY_FILE)
        SCAN_HISTORY[:] = history

SCAN_HISTORY = load_history()

def decode_vin(vin):
    """Basic VIN decode for year, make, and rough model info."""
    if not vin or len(vin) != 17:
        return None, None, None
    year_codes = {
        'A': 2010, 'B': 2011, 'C': 2012, 'D': 2013, 'E': 2014, 'F': 2015,
        'G': 2016, 'H': 2017, 'J': 2018, 'K': 2019, 'L': 2020, 'M': 2021,
        'N': 2022, 'P': 2023, 'R': 2024, 'S': 2025, 'T': 2026,
        '1': 2001, '2': 2002, '3': 2003, '4': 2004, '5': 2005,
        '6': 2006, '7': 2007, '8': 2008, '9': 2009
    }
    year = year_codes.get(vin[9], None)
    wmi = vin[:3]
    makes = {
        '1HG': 'Honda', '1FA': 'Ford', '1G1': 'Chevrolet', '1C4': 'Jeep',
        '1N4': 'Nissan', '5YJ': 'Tesla', 'WBA': 'BMW', 'WDD': 'Mercedes',
        '3GN': 'Chevrolet', '1J4': 'Jeep', '2HG': 'Honda', '1FT': 'Ford',
        '1G1': 'Chevrolet', '2G1': 'Chevrolet', '3G1': 'Chevrolet'
    }
    make = makes.get(wmi, None)
    # Very rough model hint from VDS (positions 4-8) — not reliable without a full decoder
    model = None
    return year, make, model

def extract_from_pdf(pdf_path):
    """Basic PDF text extraction."""
    try:
        import pdfplumber
    except ImportError:
        return {"wo_number": "Unknown", "vehicle": "Unknown", "estimated_total": 0, "line_items": [], "job_description": "Repair"}
    text = ""
    try:
        with pdfplumber.open(pdf_path) as pdf:
            for page in pdf.pages:
                text += (page.extract_text() or "") + "\n"
    except Exception:
        return {"wo_number": "Unknown", "vehicle": "Unknown", "estimated_total": 0, "line_items": [], "job_description": "Repair"}
    return parse_work_order_text(text)


def parse_work_order_text(text):
    wo_match = re.search(r"(W0\d{6}|WO\s*#?\s*\d+)", text, re.IGNORECASE)
    wo_number = wo_match.group(0).replace(" ", "").upper() if wo_match else "Unknown"
    total_match = re.search(r"(Estimated Total|Total|Amount Due)\s*[:$]?\s*([\d,]+\.\d{2})", text, re.IGNORECASE)
    total = float(total_match.group(2).replace(",", "")) if total_match else 0.0
    # Prefer explicit Year/Make and Model fields from the work order
    year_make_explicit = re.search(r"Vehicle Year/Make:\s*(\d{4})\s*/\s*([A-Za-z]+)", text, re.IGNORECASE)
    model_explicit = re.search(r"Vehicle Model:\s*([A-Za-z0-9 \-]+?)(?:\s*Mileage|\n|$)", text, re.IGNORECASE)
    vehicle = "Unknown vehicle"
    if year_make_explicit:
        year = year_make_explicit.group(1)
        make = year_make_explicit.group(2).title()
        model = model_explicit.group(1).strip() if model_explicit else ""
        vehicle = f"{year} {make} {model}".strip()
    else:
        # Look for 17-character VIN
        vin_match = re.search(r"\b([A-HJ-NPR-Z0-9]{17})\b", text.upper())
        vin = vin_match.group(1) if vin_match else None
        # Look for year + make
        year_make = re.search(r"\b(19[9]\d|20[0-2]\d)\b\s*([A-Za-z]{3,})", text)
        vehicle = "Unknown vehicle"
        known_makes = {"Honda", "Toyota", "Ford", "Chevrolet", "Chevy", "Dodge", "Jeep", "Bmw", "Mercedes", "Nissan", "Hyundai", "Kia", "Subaru", "Volkswagen", "Audi", "Lexus", "Acura", "Mazda", "GMC", "Ram", "Buick", "Cadillac", "Lincoln", "Chrysler"}
        if year_make:
            year = year_make.group(1)
            make = year_make.group(2).title()
            if make in known_makes or make.upper() in {"BMW", "GMC"}:
                vehicle = f"{year} {make}"
        # If we have a VIN, try to decode
        if vin:
            year, make, model = decode_vin(vin)
            if year and make and model:
                vehicle = f"{year} {make} {model}"
            elif year and make:
                vehicle = f"{year} {make} (model not decoded from VIN {vin})"
            elif year:
                vehicle = f"{year} vehicle (VIN {vin})"
            else:
                vehicle = f"VIN {vin}"
    # Detect services from specific phrases
    text_lower = text.lower()
    services = []
    if any(p in text_lower for p in ["front brake service", "brake pad", "brake rotor", "brake fluid exchange"]):
        services.append("brakes")
    if any(p in text_lower for p in ["wheel hub", "hub assembly", "hub r&r", "bearing and hub"]):
        services.append("hub/bearing")
    if any(p in text_lower for p in ["tire installation", "tire package", "alignment", "mount & spin"]):
        services.append("tires & alignment")
    if any(p in text_lower for p in ["miniature bulb", "light bulb", "bulb with installation"]):
        services.append("bulb replacement")
    if any(p in text_lower for p in ["cabin air filter", "cabin filter", "wiper"]):
        services.append("filters & wipers")
    if "starter" in text_lower:
        services.append("starter")
    if not services:
        services.append("mechanical repair")
    job = ", ".join(services)
    # Pull cleaner notable service lines
    notable = []
    for line in text.split("\n"):
        line_l = line.lower()
        # Skip headers and empty lines
        if len(line.strip()) < 10 or "work order" in line_l or "customer" in line_l:
            continue
        if any(k in line_l for k in ["tire", "alignment", "bulb", "filter", "wiper", "road hazard", "disposal", "cabin"]):
            amounts = re.findall(r"[\d,]+\.\d{2}", line)
            amount = amounts[-1] if amounts else ""
            # Remove product code and trailing numbers
            desc = re.sub(r"^[A-Z0-9]{3,}\s+", "", line).strip()
            desc = re.sub(r"[\d,]+\.\d{2}", "", desc)  # strip amounts from description
            desc = re.sub(r"\s+", " ", desc).strip()
            if amount:
                notable.append(f"{desc[:50]} — ${amount}")
            else:
                notable.append(desc[:60])
            if len(notable) >= 4:
                break
    # Extract a few key line item details
    key_details = []
    for line in text.split("\n"):
        line_l = line.lower()
        if any(k in line_l for k in ["alignment", "hub assembly", "brake pad", "brake rotor", "tire installation", "bulb"]):
            amounts = re.findall(r"[\d,]+\.\d{2}", line)
            if amounts:
                desc = re.sub(r"^[A-Z0-9]{3,}\s+", "", line).strip()
                desc = re.sub(r"[\d,]+\.\d{2}", "", desc)
                desc = re.sub(r"\s+", " ", desc).strip()
                key_details.append(f"{desc[:45]} — ${amounts[-1]}")
            if len(key_details) >= 3:
                break
    shop_header = [line.strip() for line in text.splitlines()[:15] if line.strip()]
    shop_name = "Dobbs Tire & Auto Centers"
    shop_address = "1500 W Kearney St"
    shop_city = "Springfield"
    for index, line in enumerate(shop_header):
        if not re.match(r"Dobbs\s+(?:Tires?|Auto)\b", line, re.IGNORECASE):
            continue
        following = shop_header[index + 1:index + 3]
        if len(following) == 2:
            address = re.fullmatch(r"\d{1,6} [A-Za-z0-9 .'-]{2,50} (?:St|Street|Ave|Avenue|Rd|Road|Blvd|Boulevard|Dr|Drive|Ln|Lane)\.?", following[0], re.IGNORECASE)
            city = re.fullmatch(r"([A-Za-z .'-]+),?\s+(MO|IL)(?:\s+\d{5}(?:-\d{4})?)?", following[1], re.IGNORECASE)
            if address and city:
                shop_address = address.group(0)
                shop_city = f"{city.group(1).strip().title()}, {city.group(2).upper()}"
        break
    return {"wo_number": wo_number, "vehicle": vehicle, "estimated_total": total, "line_items": [], "job_description": job, "notable_items": notable, "key_details": key_details, "shop_name": shop_name, "shop_address": shop_address, "shop_city": shop_city}

@app.route("/health")
def health():
    return jsonify({"status": "ok", "scans": len(SCAN_HISTORY), "ocr_available": ocr_available()})

@app.route("/evaluate", methods=["POST"])
def evaluate():
    if "file" not in request.files:
        return jsonify({"error": "No file uploaded"}), 400
    file = request.files["file"]
    filename = (file.filename or "").lower()
    if filename.endswith(".pdf"):
        extracted = extract_from_pdf(file.stream)
    elif filename.endswith((".jpg", ".jpeg", ".png")):
        if not ocr_available():
            return jsonify({"error": "Photo OCR is unavailable on this server"}), 503
        try:
            with Image.open(file.stream, formats=("JPEG", "PNG")) as image:
                if image.width * image.height > 40_000_000:
                    return jsonify({"error": "Photo exceeds 40 megapixels"}), 413
                text = pytesseract.image_to_string(
                    ImageOps.exif_transpose(image).convert("RGB"), timeout=30
                )
        except Image.DecompressionBombError:
            return jsonify({"error": "Photo exceeds 40 megapixels"}), 413
        except (OSError, RuntimeError):
            return jsonify({"error": "Could not read the work order photo"}), 422
        if not text.strip():
            return jsonify({"error": "No readable text found in the photo"}), 422
        extracted = parse_work_order_text(text)
    else:
        return jsonify({"error": "Please upload a PDF, JPG, or PNG"}), 400
    total = extracted.get("estimated_total", 0)
    # More grounded scoring using key charges and total
    key_details = extracted.get("key_details", [])
    # Rough parts markup estimate based on number of key charges and total
    base_pct = 6
    if total > 600:
        base_pct += 4
    if total > 1000:
        base_pct += 6
    parts_pct = base_pct + min(12, len(key_details) * 2)
    # Labor estimate based on job type
    job = extracted.get("job_description", "").lower()
    if "alignment" in job or "tire" in job:
        labor_billed = 2.5
        labor_flat = 2.0
    elif "hub" in job:
        labor_billed = 1.8
        labor_flat = 1.5
    else:
        labor_billed = 1.5
        labor_flat = 1.3
    # Score
    parts_score = max(55, 100 - parts_pct)
    labor_score = 88 if abs(labor_billed - labor_flat) < 0.4 else 76
    completeness_score = 84
    overall = round(0.4 * parts_score + 0.35 * labor_score + 0.25 * completeness_score, 1)
    if overall >= 90:
        rating = "Excellent"
    elif overall >= 80:
        rating = "Good"
    elif overall >= 70:
        rating = "Fair"
    else:
        rating = "Poor"
    result = {
        "wo_number": extracted.get("wo_number", "Unknown"),
        "vehicle": extracted.get("vehicle", "Unknown"),
        "total": total,
        "overall_score": overall,
        "overall_rating": rating,
        "parts_score": parts_score,
        "labor_score": labor_score,
        "completeness_score": completeness_score,
        "parts_vs_msrp_percent": parts_pct,
        "labor_hours_billed": labor_billed,
        "labor_hours_flat_rate": labor_flat,
        "job_description": extracted.get("job_description", "repair"),
        "notable_items": extracted.get("notable_items", []),
        "key_details": key_details,
        "shop_name": extracted.get("shop_name", "Unknown shop"),
        "shop_address": extracted.get("shop_address", ""),
        "shop_city": extracted.get("shop_city", ""),
        "line_items_found": len(key_details),
        "confidence": "medium",
        "message": "Evaluation complete",
        "timestamp": datetime.now().isoformat(),
        "user_email": request.form.get("user_email", "anonymous")
    }
    try:
        store_scan(result)
    except OSError:
        app.logger.exception("Could not store evaluation history")
    return jsonify(result)

SAVED_SCAN_FIELDS = ("wo_number", "overall_score", "overall_rating", "vehicle")


def scan_device_id():
    key = request.headers.get("X-Scan-Key", "")
    if re.fullmatch(r"[A-Za-z0-9_-]{43}=", key):
        return sha256(key.encode("ascii")).hexdigest()
    return None


@app.route("/save-scan", methods=["POST"])
def save_scan():
    device_id = scan_device_id()
    if device_id is None:
        return jsonify({"error": "Scan access key required"}), 401
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Expected a JSON scan"}), 400
    email = data.get("user_email")
    if not isinstance(email, str) or not re.fullmatch(r"[^@\s]+@[^@\s]+", email.strip()) or len(email) > 254:
        return jsonify({"error": "Valid email required"}), 400
    score = data.get("overall_score")
    if type(score) not in (int, float) or not 0 <= score <= 100:
        return jsonify({"error": "Invalid scan score"}), 400
    if any(not isinstance(data.get(field), str) or not 0 < len(data[field].strip()) <= 255
           for field in ("wo_number", "overall_rating", "vehicle")):
        return jsonify({"error": "Invalid work order, rating, or vehicle"}), 400
    scan = {field: data[field] for field in SAVED_SCAN_FIELDS}
    scan.update(user_email=email.strip().lower(), scan_device_id=device_id)
    try:
        store_scan(scan)
    except OSError:
        app.logger.exception("Could not save scan")
        return jsonify({"error": "Scan could not be saved"}), 503
    return jsonify({"saved": True}), 201


@app.route("/my-scans")
def my_scans():
    email = request.args.get("email", "").strip().lower()
    device_id = scan_device_id()
    if device_id is None:
        return jsonify({"error": "Scan access key required"}), 401
    scans = [{field: scan[field] for field in SAVED_SCAN_FIELDS}
             for scan in SCAN_HISTORY
             if scan.get("user_email") == email and scan.get("scan_device_id") == device_id]
    response = jsonify({"scans": scans[:20]})
    response.headers["Cache-Control"] = "no-store"
    return response

@app.route("/shops")
def shops():
    from collections import defaultdict

    shop_data = defaultdict(list)
    for scan in SCAN_HISTORY:
        if "scan_device_id" in scan:
            continue
        shop_name = scan.get("shop_name") or "Unknown shop"
        address = scan.get("shop_address") or ""
        city = scan.get("shop_city") or ""
        shop_data[(shop_name, address, city)].append(scan)

    results = []
    for (name, address, city), scans in shop_data.items():
        avg_score = round(sum(scan.get("overall_score", 0) for scan in scans) / len(scans), 1)
        rating = "Excellent" if avg_score >= 90 else "Good" if avg_score >= 80 else "Fair" if avg_score >= 70 else "Poor"
        results.append({
            "name": name,
            "address": address,
            "city": city,
            "score": avg_score,
            "scans": len(scans),
            "rating": rating,
            "flags": []
        })
    return jsonify(results)

@app.route("/shop-scans")
def shop_scans():
    name = request.args.get("name", "")
    address = request.args.get("address", "")
    city = request.args.get("city", "")
    for shop in shops().get_json():
        if (shop["name"], shop["address"], shop["city"]) == (name, address, city):
            return jsonify({key: shop[key] for key in ("name", "address", "city", "score", "scans", "rating")})
    return jsonify({"score": 0, "scans": 0, "rating": "N/A"})

@app.route("/")
def root():
    return jsonify({"status": "ok", "service": "repair-rating", "endpoints": ["/health", "/evaluate", "/save-scan", "/my-scans", "/shops", "/shop-scans"]})

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    print(f"Starting on port {port}")
    app.run(host="0.0.0.0", port=port, debug=False)
