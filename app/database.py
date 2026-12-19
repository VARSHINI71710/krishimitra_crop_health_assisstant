"""SQLite storage for scans, alerts and optimizer plans.

Uses only the Python standard library (sqlite3). Each call opens a short-lived
connection, which is simple and safe with FastAPI's thread pool.
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Any, Iterator

from app.config import settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS scans (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at   TEXT    NOT NULL,
    crop         TEXT    NOT NULL,
    disease      TEXT    NOT NULL,
    class_name   TEXT    NOT NULL,
    is_healthy   INTEGER NOT NULL,
    confidence   REAL    NOT NULL,
    top3_json    TEXT    NOT NULL,
    demo_mode    INTEGER NOT NULL,
    image_file   TEXT,
    place        TEXT
);

CREATE TABLE IF NOT EXISTS alerts (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at  TEXT    NOT NULL,
    alert_key   TEXT    NOT NULL UNIQUE,   -- prevents duplicate alerts
    kind        TEXT    NOT NULL,          -- 'weather' | 'disease'
    level       TEXT    NOT NULL,          -- 'Low' | 'Medium' | 'High'
    title_en    TEXT    NOT NULL,
    title_ta    TEXT    NOT NULL,
    message_en  TEXT    NOT NULL,
    message_ta  TEXT    NOT NULL,
    active      INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS plans (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at  TEXT NOT NULL,
    crop        TEXT NOT NULL,
    acres       REAL NOT NULL,
    soil        TEXT NOT NULL,
    stage       TEXT NOT NULL,
    summary_json TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_scans_created ON scans(created_at);
CREATE INDEX IF NOT EXISTS idx_alerts_active ON alerts(active, created_at);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    settings.database_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(settings.database_path, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Create tables if they do not exist. Safe to call many times."""
    with get_conn() as conn:
        conn.executescript(SCHEMA)


# ----------------------------------------------------------------- scans ----
def add_scan(*, crop: str, disease: str, class_name: str, is_healthy: bool,
             confidence: float, top3: list[dict], demo_mode: bool,
             image_file: str | None, place: str | None) -> int:
    with get_conn() as conn:
        cur = conn.execute(
            """INSERT INTO scans (created_at, crop, disease, class_name, is_healthy,
               confidence, top3_json, demo_mode, image_file, place)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (now_iso(), crop, disease, class_name, int(is_healthy), float(confidence),
             json.dumps(top3), int(demo_mode), image_file, place),
        )
        return int(cur.lastrowid)


def _scan_row(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    d["is_healthy"] = bool(d["is_healthy"])
    d["demo_mode"] = bool(d["demo_mode"])
    d["top3"] = json.loads(d.pop("top3_json"))
    d["image_url"] = f"/uploads/{d['image_file']}" if d.get("image_file") else None
    return d


def list_scans(limit: int = 20) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM scans ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [_scan_row(r) for r in rows]


def get_scan(scan_id: int) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM scans WHERE id = ?", (scan_id,)).fetchone()
    return _scan_row(row) if row else None


def delete_scan(scan_id: int) -> str | None:
    """Delete a scan. Returns its image file name (so the caller can remove it)."""
    with get_conn() as conn:
        row = conn.execute("SELECT image_file FROM scans WHERE id = ?", (scan_id,)).fetchone()
        if not row:
            return None
        conn.execute("DELETE FROM scans WHERE id = ?", (scan_id,))
        return row["image_file"] or ""


def health_trend(days: int = 30) -> list[dict[str, Any]]:
    """Per-day counts of healthy vs diseased scans for the trend chart."""
    since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    with get_conn() as conn:
        rows = conn.execute(
            """SELECT substr(created_at, 1, 10) AS day,
                      COUNT(*)                  AS total,
                      SUM(is_healthy)           AS healthy
               FROM scans WHERE created_at >= ?
               GROUP BY day ORDER BY day""",
            (since,),
        ).fetchall()
    trend = []
    for r in rows:
        total, healthy = int(r["total"]), int(r["healthy"] or 0)
        trend.append({
            "date": r["day"],
            "total": total,
            "healthy": healthy,
            "diseased": total - healthy,
            "health_pct": round(100 * healthy / total, 1) if total else 0.0,
        })
    return trend


def scan_stats() -> dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS total, COALESCE(SUM(is_healthy),0) AS healthy FROM scans"
        ).fetchone()
        top = conn.execute(
            """SELECT class_name, COUNT(*) AS n FROM scans WHERE is_healthy = 0
               GROUP BY class_name ORDER BY n DESC LIMIT 1"""
        ).fetchone()
    total, healthy = int(row["total"]), int(row["healthy"])
    return {
        "total_scans": total,
        "healthy_scans": healthy,
        "diseased_scans": total - healthy,
        "health_pct": round(100 * healthy / total, 1) if total else None,
        "most_common_disease": top["class_name"] if top else None,
    }


# ---------------------------------------------------------------- alerts ----
def upsert_alert(*, alert_key: str, kind: str, level: str, title_en: str, title_ta: str,
                 message_en: str, message_ta: str) -> None:
    """Insert an alert, or refresh it if the same key already exists."""
    with get_conn() as conn:
        conn.execute(
            """INSERT INTO alerts (created_at, alert_key, kind, level, title_en, title_ta,
                                   message_en, message_ta, active)
               VALUES (?,?,?,?,?,?,?,?,1)
               ON CONFLICT(alert_key) DO UPDATE SET
                   level=excluded.level, title_en=excluded.title_en,
                   title_ta=excluded.title_ta, message_en=excluded.message_en,
                   message_ta=excluded.message_ta""",
            (now_iso(), alert_key, kind, level, title_en, title_ta, message_en, message_ta),
        )


def list_active_alerts(max_age_days: int = 7) -> list[dict[str, Any]]:
    since = (datetime.now(timezone.utc) - timedelta(days=max_age_days)).isoformat()
    with get_conn() as conn:
        rows = conn.execute(
            """SELECT * FROM alerts WHERE active = 1 AND created_at >= ?
               ORDER BY CASE level WHEN 'High' THEN 0 WHEN 'Medium' THEN 1 ELSE 2 END,
                        id DESC""",
            (since,),
        ).fetchall()
    return [dict(r) | {"active": bool(r["active"])} for r in rows]


def dismiss_alert(alert_id: int) -> bool:
    with get_conn() as conn:
        cur = conn.execute("UPDATE alerts SET active = 0 WHERE id = ?", (alert_id,))
        return cur.rowcount > 0


# ----------------------------------------------------------------- plans ----
def add_plan(*, crop: str, acres: float, soil: str, stage: str, summary: dict) -> int:
    with get_conn() as conn:
        cur = conn.execute(
            """INSERT INTO plans (created_at, crop, acres, soil, stage, summary_json)
               VALUES (?,?,?,?,?,?)""",
            (now_iso(), crop, acres, soil, stage, json.dumps(summary)),
        )
        return int(cur.lastrowid)


def list_plans(limit: int = 5) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM plans ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["summary"] = json.loads(d.pop("summary_json"))
        out.append(d)
    return out
