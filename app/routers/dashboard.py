"""Farm dashboard: scan history, health trend, alerts, recent plans."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from app import database
from app.config import settings
from app.services import knowledge
from app.services.classifier import classifier

router = APIRouter(prefix="/api", tags=["Dashboard"])


def _with_names(scan: dict) -> dict:
    info = knowledge.disease_info(scan["class_name"])
    return {**scan, "crop_name": info["crop"], "disease_name": info["disease"]}


@router.get("/dashboard")
def dashboard(days: int = Query(30, ge=1, le=365)):
    stats = database.scan_stats()
    stats["most_common_disease_name"] = (
        knowledge.disease_info(stats["most_common_disease"])["disease"]
        if stats["most_common_disease"] else None
    )
    return {
        "stats": stats,
        "trend": database.health_trend(days),
        "recent_scans": [_with_names(s) for s in database.list_scans(12)],
        "alerts": database.list_active_alerts(),
        "recent_plans": database.list_plans(3),
        "model": classifier.status(),
    }


@router.get("/scans")
def scans(limit: int = Query(20, ge=1, le=200)):
    return {"scans": [_with_names(s) for s in database.list_scans(limit)]}


@router.get("/scans/{scan_id}")
def scan(scan_id: int):
    s = database.get_scan(scan_id)
    if not s:
        raise HTTPException(404, "Scan not found.")
    return {"scan": _with_names(s), "treatment": knowledge.disease_info(s["class_name"])}


@router.delete("/scans/{scan_id}")
def delete_scan(scan_id: int):
    image_file = database.delete_scan(scan_id)
    if image_file is None:
        raise HTTPException(404, "Scan not found.")
    if image_file:
        (settings.upload_dir / image_file).unlink(missing_ok=True)
    return {"deleted": scan_id}


@router.post("/alerts/{alert_id}/dismiss")
def dismiss_alert(alert_id: int):
    if not database.dismiss_alert(alert_id):
        raise HTTPException(404, "Alert not found.")
    return {"dismissed": alert_id}
