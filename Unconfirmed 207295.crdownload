#!/usr/bin/env python3
"""
Simple SQLite persistence layer for Repair Rating scans.
"""
import sqlite3
from pathlib import Path
from datetime import datetime

DB_PATH = Path("/workspace/artifacts/repair_rating.db")

def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with get_conn() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS scans (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                wo_number TEXT,
                user_email TEXT,
                vehicle TEXT,
                overall_score REAL,
                overall_rating TEXT,
                parts_score REAL,
                labor_score REAL,
                completeness_score REAL,
                shop TEXT,
                created_at TEXT
            )
        """)
        conn.commit()

def save_scan(scan: dict):
    with get_conn() as conn:
        conn.execute("""
            INSERT INTO scans (wo_number, user_email, vehicle, overall_score, overall_rating,
                               parts_score, labor_score, completeness_score, shop, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            scan.get("wo_number"),
            scan.get("user_email"),
            scan.get("vehicle"),
            scan.get("overall_score"),
            scan.get("overall_rating"),
            scan.get("parts_score"),
            scan.get("labor_score"),
            scan.get("completeness_score"),
            scan.get("shop"),
            datetime.now().isoformat(),
        ))
        conn.commit()

def get_user_scans(email: str):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM scans WHERE user_email = ? ORDER BY id DESC",
            (email,)
        ).fetchall()
        return [dict(r) for r in rows]

def get_shop_stats():
    """Aggregate average score and scan count by shop."""
    with get_conn() as conn:
        rows = conn.execute("""
            SELECT shop, COUNT(*) as scans, AVG(overall_score) as avg_score
            FROM scans
            WHERE shop IS NOT NULL AND shop != ''
            GROUP BY shop
        """).fetchall()
        return [dict(r) for r in rows]

def get_recent_scans(limit=50):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM scans ORDER BY id DESC LIMIT ?",
            (limit,)
        ).fetchall()
        return [dict(r) for r in rows]

if __name__ == "__main__":
    init_db()
    print(f"Database initialized at {DB_PATH}")
