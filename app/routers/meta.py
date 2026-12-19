"""Health check and the option lists used to build the forms."""
from __future__ import annotations

from fastapi import APIRouter

from app.config import settings
from app.services import knowledge
from app.services.classifier import classifier

router = APIRouter(prefix="/api", tags=["App info"])


@router.get("/health")
def health():
    return {"status": "ok", "app": settings.app_name, "version": settings.version,
            "model": classifier.status()}


@router.get("/options")
def options():
    data = knowledge.crop_data()
    return {
        "optimizer_crops": [{"id": k, "name": v["name"]} for k, v in data["crops"].items()],
        "soils": [{"id": k, "name": v["name"]} for k, v in data["soils"].items()],
        "stages": [{"id": k, "name": v["name"]} for k, v in data["stages"].items()],
        "scan_crops": knowledge.scan_crop_options(),
        "locations": knowledge.locations(),
        "default_location": {"name": settings.default_place, "lat": settings.default_lat,
                             "lon": settings.default_lon},
    }
