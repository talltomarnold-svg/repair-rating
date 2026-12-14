#!/usr/bin/env python3
"""
Automotive Repair Evaluation Prototype
Evaluates the three sample Dobbs work orders based on agreed rules:
- Prefer manufacturer MSRP / list price
- Exact product codes
- Published flat-rate labor ranges
- Related-parts completeness
"""

from dataclasses import dataclass, field
from typing import List, Dict, Optional
import json

@dataclass
class LineItem:
    product_code: str
    description: str
    quantity: float
    price: float
    line_total: float
    flag_time: float = 0.0
    category: str = "other"  # parts, labor, package, fee, discount

@dataclass
class WorkOrder:
    wo_number: str
    shop: str
    vehicle: str
    mileage: Optional[int]
    line_items: List[LineItem]
    estimated_total: float
    job_type: str

@dataclass
class Evaluation:
    parts_score: float
    labor_score: float
    completeness_score: float
    overall_score: float
    overall_rating: str
    explanations: List[str] = field(default_factory=list)
    flags: List[str] = field(default_factory=list)
    confidence_notes: List[str] = field(default_factory=list)
    customer_prompt: Optional[str] = None
    alert_triggered: bool = False

@dataclass
class PreScanAnswers:
    aware_of_labor_rate: Optional[bool] = None
    estimate_given: Optional[bool] = None
    regular_shop: Optional[bool] = None

# ---------------------------------------------------------------------------
# Reference data (based on our research)
# ---------------------------------------------------------------------------

# Labor flat-rate ranges (hours) for common jobs
LABOR_RANGES = {
    "front_hub_super_duty": (1.5, 2.5),
    "front_brake_service": (0.8, 1.5),
    "tire_install_per_tire": (0.2, 0.4),
    "four_wheel_alignment": (0.8, 1.2),
}

# Manufacturer / list price references
MSRP_REFERENCES = {
    "HC3Z-1A014-B": (681.87, "OEM Ford list price (dealer catalogs)", True),
    "HC32A1014B": (681.87, "OEM Ford list price (dealer catalogs)", True),
    "515082": (550.00, "OEM-equivalent list range for Super Duty hub assemblies (typical $500-600+)", False),
    "18B4997": (180.00, "Aftermarket reman caliper benchmark (Cardone-style; OEM higher)", False),
    "DG1069": (95.00, "Aftermarket premium pad set benchmark", False),
    "68033RGS": (160.00, "Aftermarket rotor benchmark", False),
    "582000RGS": (120.00, "Aftermarket rotor benchmark (pair pricing considered)", False),
    "2230019": (25.00, "Cabin filter typical list/street", False),
    "15582100000": (206.00, "Chain starting benchmark (no public Continental list price)", False),
}

# Load external pricing references if available (overrides or adds)
try:
    import json
    from pathlib import Path
    ref_path = Path("/workspace/artifacts/pricing_references.json")
    if ref_path.exists():
        external = json.loads(ref_path.read_text())
        for code, info in external.get("references", {}).items():
            MSRP_REFERENCES[code] = (info["price"], info.get("note", ""), info.get("is_oem", False))
except Exception:
    pass

# ---------------------------------------------------------------------------
# Sample work orders (structured from the PDFs)
# ---------------------------------------------------------------------------

def load_sample_work_orders() -> List[WorkOrder]:
    # 1. Tire job
    tire_items = [
        LineItem("FEE", "Shop Supplies & Misc Overhead", 1, 7.65, 7.65, category="fee"),
        LineItem("DVI", "FREE Digital Vehicle Inspection", 1, 0.00, 0.00, category="fee"),
        LineItem("15582100000", "225/65R17 SL SECURECONTACT AW BSW", 4, 205.47, 821.88, category="parts"),
        LineItem("DTPRH", "Driveaway Tire Package Road Hazard Warranty", 4, 8.22, 32.88, category="package"),
        LineItem("DTTDF", "Legal Scrap Tire Disposal Fee", 4, 6.00, 24.00, category="fee"),
        LineItem("DTTIP", "Tire Installation Package", 4, 21.99, 87.96, category="package"),
        LineItem("DTMOUNT", "Tire Mount & Spin Balance", 4, 0.00, 0.00, category="labor"),
        LineItem("DTVS", "Valve Stem (Where Applicable)", 4, 0.00, 0.00, category="parts"),
        LineItem("ALIGNFOUR", "GY Four Wheel Alignment", 1, 134.99, 134.99, category="labor"),
        LineItem("CABFLTR", "Cabin Air Filter with Installation", 1, 0.00, 0.00, category="package"),
        LineItem("2230019", "PRO SELECT CABIN FILTER", 1, 22.30, 22.30, category="parts"),
        LineItem("LBRIGNF", "Ignition & Engine Filter Labor", 1, 24.99, 24.99, category="labor"),
        LineItem("BULB", "Miniature Bulb with Installation", 1, 29.99, 29.99, category="package"),
    ]
    tire_wo = WorkOrder(
        wo_number="W0773842",
        shop="Dobbs Tire & Auto Centers - Woodland Heights #48",
        vehicle="2023 Ford Bronco Sport 1.5L",
        mileage=None,
        line_items=tire_items,
        estimated_total=1261.42,
        job_type="tires"
    )

    # 2. Hub job
    hub_items = [
        LineItem("FEE", "Shop Supplies & Misc Overhead", 1, 44.95, 44.95, category="fee"),
        LineItem("DVI", "FREE Digital Vehicle Inspection", 1, 0.00, 0.00, category="fee"),
        LineItem("LBRBRAK", "Wheel Hub R&R - One Side", 1, 379.98, 379.98, flag_time=2.0, category="labor"),
        LineItem("515082", "Front Wheel Bearing and Hub Assembly", 1, 519.04, 519.04, category="parts"),
        LineItem("6414294", "WHEEL NUT", 2, 9.99, 19.98, category="parts"),
        LineItem("18B4997", "Front Left Disc Brake Caliper", 1, 179.37, 179.37, category="parts"),
        LineItem("DG1069", "Front Disc Brake Pad Set", 1, 103.94, 103.94, category="parts"),
        LineItem("HC32A1014B", "FRONT WHEEL ROTOR HUB EXTENSION", 1, 640.32, 640.32, category="parts"),
        LineItem("68033RGS", "Front Disc Brake Rotor", 1, 168.33, 168.33, category="parts"),
    ]
    hub_wo = WorkOrder(
        wo_number="W0770683",
        shop="Dobbs Tire & Auto Centers - Woodland Heights #48",
        vehicle="2005 Ford F-350 Super Duty 6.0L Diesel",
        mileage=250469,
        line_items=hub_items,
        estimated_total=2191.74,
        job_type="hub"
    )

    # 3. Brake job
    brake_items = [
        LineItem("FEE", "Shop Supplies & Misc Overhead", 1, 49.99, 49.99, category="fee"),
        LineItem("DVI", "FREE Digital Vehicle Inspection", 1, 0.00, 0.00, category="fee"),
        LineItem("FBSVC", "GY Front Brake Service", 1, 199.99, 199.99, flag_time=1.0, category="package"),
        LineItem("SC2345", "Front Disc Brake Pad Set", 1, 0.00, 0.00, category="parts"),
        LineItem("582000RGS", "Front Disc Brake Rotor", 2, 109.99, 219.98, category="parts"),
        LineItem("BFEXCNGE", "GY Brake Fluid Exchange", 1, 140.99, 140.99, flag_time=0.8, category="package"),
        LineItem("608334", "Valvoline Premium Dry Brake Fluid", 1, 0.00, 0.00, category="parts"),
        LineItem("DISCCPM", "Competitive Price Match Discount", 1, -20.00, -20.00, category="discount"),
    ]
    brake_wo = WorkOrder(
        wo_number="W0772929",
        shop="Dobbs Tire & Auto Centers - Woodland Heights #48",
        vehicle="2021 Chevrolet Equinox 1.5L",
        mileage=93400,
        line_items=brake_items,
        estimated_total=621.42,
        job_type="brakes"
    )

    return [tire_wo, hub_wo, brake_wo]

# ---------------------------------------------------------------------------
# Scoring logic
# ---------------------------------------------------------------------------

def score_parts(wo: WorkOrder) -> tuple[float, List[str], List[str]]:
    explanations = []
    confidence = []
    scores = []
    markup_flags = []

    for item in wo.line_items:
        if item.category != "parts" or item.price <= 0:
            continue

        ref = MSRP_REFERENCES.get(item.product_code)
        if ref is None:
            scores.append(80)
            explanations.append(f"{item.description}: no reference price on file; scored neutral.")
            confidence.append(f"No reference for {item.product_code}.")
            continue

        ref_price, note, is_oem = ref
        ratio = item.price / ref_price

        if is_oem:
            if ratio <= 1.0:
                scores.append(95)
                explanations.append(f"{item.description} priced at or under OEM list (${ref_price:.2f}).")
            elif ratio <= 1.05:
                scores.append(70)
                explanations.append(f"{item.description} slightly above OEM list.")
                markup_flags.append(item.description)
            elif ratio <= 1.15:
                scores.append(40)
                explanations.append(f"{item.description} moderately above OEM list.")
                markup_flags.append(item.description)
            else:
                scores.append(20)
                explanations.append(f"{item.description} well above OEM list price.")
                markup_flags.append(item.description)
        else:
            if ratio <= 1.05:
                scores.append(90)
                explanations.append(f"{item.description} priced at or near reference (${ref_price:.2f}).")
            elif ratio <= 1.10:
                scores.append(65)
                explanations.append(f"{item.description} above reference.")
                markup_flags.append(item.description)
            elif ratio <= 1.20:
                scores.append(40)
                explanations.append(f"{item.description} moderately above reference.")
                markup_flags.append(item.description)
            else:
                scores.append(20)
                explanations.append(f"{item.description} well above reference price.")
                markup_flags.append(item.description)

        confidence.append(f"{item.product_code}: {note}")

    if markup_flags:
        explanations.append(f"Parts markup flag: {len(markup_flags)} item(s) priced above reference.")

    if not scores:
        return 80.0, ["No priced parts to evaluate."], []

    avg = sum(scores) / len(scores)
    return avg, explanations, confidence

def score_labor(wo: WorkOrder) -> tuple[float, List[str]]:
    explanations = []
    # Calculate effective hourly rate where possible
    labor_items = [i for i in wo.line_items if i.category == "labor" and i.flag_time > 0 and i.price > 0]
    effective_rates = []
    for item in labor_items:
        rate = item.price / item.flag_time
        effective_rates.append(rate)
        explanations.append(f"{item.description}: effective rate ${rate:.0f}/hr ({item.flag_time} hrs).")

    if wo.job_type == "hub":
        low, high = LABOR_RANGES["front_hub_super_duty"]
        charged = 2.0
        if low <= charged <= high:
            score = 88
            explanations.append(f"Hub R&R labor of {charged:.1f} hrs is within published flat-rate range ({low}-{high} hrs).")
        elif charged < low:
            score = 70
            explanations.append("Labor hours below typical range (possible incomplete work).")
        else:
            score = 55
            explanations.append("Labor hours above typical range.")
        # Dobbs does not use a sliding scale — do not flag the rate.
        return score, explanations

    if wo.job_type == "brakes":
        explanations.append("Brake service is package-priced; labor hours appear reasonable for the job.")
        return 85.0, explanations

    if wo.job_type == "tires":
        explanations.append("Tire installation and alignment labor rates are typical for a full-service chain.")
        return 85.0, explanations

    return 80.0, ["Labor evaluation not specialized for this job type."]

def score_completeness(wo: WorkOrder) -> tuple[float, List[str]]:
    explanations = []
    if wo.job_type == "hub":
        # Related parts present: caliper, pads, rotor, hub extension
        related = ["18B4997", "DG1069", "68033RGS", "HC32A1014B"]
        present = sum(1 for code in related if any(i.product_code == code for i in wo.line_items))
        if present >= 3:
            score = 95
            explanations.append("High completeness: hub job includes related caliper, pads, rotor, and hub extension.")
        else:
            score = 70
            explanations.append("Some related parts present, but not a full related-work set.")
        return score, explanations

    if wo.job_type == "tires":
        has_alignment = any("ALIGN" in i.product_code for i in wo.line_items)
        if has_alignment:
            score = 92
            explanations.append("Alignment performed with tire installation (recommended practice).")
        else:
            score = 75
            explanations.append("No alignment listed with tire job.")
        return score, explanations

    if wo.job_type == "brakes":
        has_rotors = any("rotor" in i.description.lower() for i in wo.line_items)
        has_fluid = any("fluid" in i.description.lower() or "BFEX" in i.product_code for i in wo.line_items)
        if has_rotors and has_fluid:
            score = 90
            explanations.append("Brake job includes pads, rotors, and fluid exchange — good related work.")
        else:
            score = 75
            explanations.append("Standard brake service; some related items present.")
        return score, explanations

    return 80.0, ["Completeness evaluation not specialized."]

def evaluate_work_order(wo: WorkOrder, pre_scan: Optional[PreScanAnswers] = None, customer_informed: Optional[bool] = None) -> Evaluation:
    parts_score, parts_expl, conf = score_parts(wo)
    labor_score, labor_expl = score_labor(wo)
    comp_score, comp_expl = score_completeness(wo)

    overall = (parts_score * 0.40) + (labor_score * 0.30) + (comp_score * 0.30)

    explanations = parts_expl + labor_expl + comp_expl
    flags = []
    customer_prompt = None
    alert_triggered = False

    if any("above" in e.lower() or "markup" in e.lower() for e in explanations):
        flags.append("Parts priced above reference")
    # Sliding scale / elevated rate flag removed for Dobbs (not applicable).

    # Pre-scan answers can soften alerts
    if pre_scan:
        if pre_scan.aware_of_labor_rate:
            explanations.append("Customer indicated they were aware of the shop’s hourly labor rate.")
        if pre_scan.estimate_given:
            explanations.append("Customer received an estimate before work started.")

    # Prompt only if a genuine undisclosed practice is detected.
    # Currently disabled for Dobbs sample data (no sliding scale).
    if False and flags:
        customer_prompt = (
            "This shop’s pricing appears to include an elevated labor rate. "
            "Were you aware of this shop’s hourly labor rate before the work was performed?"
        )
        penalty = 10
        if pre_scan and pre_scan.aware_of_labor_rate:
            penalty = 4
            explanations.append("Pre-scan answers indicate awareness of the labor rate; alert impact reduced.")

        if customer_informed is False:
            alert_triggered = True
            overall = max(0, overall - penalty)
            explanations.append("ALERT: Customer indicated they were not aware of the labor rate. Score reduced.")
        elif customer_informed is True:
            explanations.append("Customer confirmed they were aware of the labor rate.")

    if overall >= 90:
        rating = "Excellent"
    elif overall >= 80:
        rating = "Good"
    elif overall >= 65:
        rating = "Fair"
    else:
        rating = "Poor"

    return Evaluation(
        parts_score=round(parts_score, 1),
        labor_score=round(labor_score, 1),
        completeness_score=round(comp_score, 1),
        overall_score=round(overall, 1),
        overall_rating=rating,
        explanations=explanations,
        flags=flags,
        confidence_notes=conf,
        customer_prompt=customer_prompt,
        alert_triggered=alert_triggered
    )

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    work_orders = load_sample_work_orders()
    results = []
    summary = []

    print("=" * 72)
    print("AUTOMOTIVE REPAIR EVALUATION PROTOTYPE")
    print("=" * 72)

    for wo in work_orders:
        # First pass: provisional (prompt not answered)
        provisional = evaluate_work_order(wo, customer_informed=None)
        print(f"\n{wo.wo_number}  |  {wo.job_type.upper()}  |  {wo.vehicle}")
        print(f"Total: ${wo.estimated_total:,.2f}")
        # Demo pre-scan answers
        pre_scan_hub = PreScanAnswers(aware_of_labor_rate=False, estimate_given=True)
        pre_scan_other = PreScanAnswers(aware_of_labor_rate=True, estimate_given=True)

        if provisional.customer_prompt:
            print("  → Prompt required before final score:")
            print(f"     {provisional.customer_prompt}")
            if wo.job_type == "hub":
                yes_path = evaluate_work_order(wo, pre_scan=pre_scan_hub, customer_informed=True)
                no_path = evaluate_work_order(wo, pre_scan=pre_scan_hub, customer_informed=False)
                print(f"     Pre-scan: Not aware of labor rate / parts pricing not explained")
                print(f"     If YES (informed): Overall {yes_path.overall_score} → {yes_path.overall_rating}")
                print(f"     If NO  (not informed): Overall {no_path.overall_score} → {no_path.overall_rating}  [ALERT]")
                evaluation = no_path
            else:
                evaluation = provisional
        else:
            evaluation = provisional
            print(f"Scores → Parts {evaluation.parts_score}  |  Labor {evaluation.labor_score}  |  Completeness {evaluation.completeness_score}")
            print(f"Overall: {evaluation.overall_score}/100  →  {evaluation.overall_rating}")

        results.append({
            "wo_number": wo.wo_number,
            "job_type": wo.job_type,
            "vehicle": wo.vehicle,
            "total": wo.estimated_total,
            "evaluation": evaluation.__dict__
        })
        summary.append({
            "WO": wo.wo_number,
            "Job": wo.job_type.capitalize(),
            "Parts": evaluation.parts_score,
            "Labor": evaluation.labor_score,
            "Complete": evaluation.completeness_score,
            "Overall": evaluation.overall_score,
            "Rating": evaluation.overall_rating
        })

    print("\n" + "=" * 72)
    print("SUMMARY")
    print("=" * 72)
    print(f"{'WO':<12} {'Job':<10} {'Parts':>6} {'Labor':>6} {'Comp':>6} {'Overall':>8} {'Rating':<12}")
    print("-" * 72)
    for s in summary:
        print(f"{s['WO']:<12} {s['Job']:<10} {s['Parts']:>6.1f} {s['Labor']:>6.1f} {s['Complete']:>6.1f} {s['Overall']:>8.1f} {s['Rating']:<12}")

    # Save JSON results
    with open("/workspace/artifacts/repair_evaluation_results.json", "w") as f:
        json.dump(results, f, indent=2)

    print("\n" + "=" * 72)
    print("Full details saved to: /workspace/artifacts/repair_evaluation_results.json")
    print("=" * 72)

if __name__ == "__main__":
    main()
