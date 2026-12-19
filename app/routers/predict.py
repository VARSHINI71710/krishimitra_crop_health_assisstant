"""Leaf photo upload -> disease prediction + bilingual treatment advice."""
from __future__ import annotations

import logging
import uuid
from typing import Optional

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool

from app import database
from app.config import settings
from app.services import alerts, knowledge
from app.services.classifier import ImageValidationError, classifier, load_image, thumbnail_jpeg

router = APIRouter(prefix="/api", tags=["Disease detection"])
log = logging.getLogger("krishimitra.predict")

ALLOWED_TYPES = {"image/jpeg", "image/jpg", "image/png", "image/webp", "image/heic",
                 "application/octet-stream", ""}   # some phones send octet-stream


def _localise_top3(top3: list[dict]) -> list[dict]:
    out = []
    for item in top3:
        info = knowledge.disease_info(item["class_name"])
        out.append({**item, "crop": info["crop"], "disease": info["disease"]})
    return out


@router.post("/predict")
async def predict(
    file: UploadFile = File(..., description="Photo of a single leaf (JPG/PNG/WebP)"),
    crop_hint: Optional[str] = Form(None, description="Optional crop id, e.g. 'Tomato'"),
    place: Optional[str] = Form(None, max_length=80),
):
    # ---- 1. Basic checks on the upload -----------------------------------
    if (file.content_type or "").lower() not in ALLOWED_TYPES and not (file.content_type or "").startswith("image/"):
        raise HTTPException(415, "Please upload an image file (JPG, PNG or WebP).")

    max_bytes = settings.max_upload_mb * 1024 * 1024
    data = await file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(413, f"Photo is too large. The limit is {settings.max_upload_mb} MB.")

    valid_hints = {c["id"] for c in knowledge.scan_crop_options()}
    hint = crop_hint.strip() if crop_hint and crop_hint.strip() else None
    if hint and hint not in valid_hints:
        raise HTTPException(422, f"Unknown crop '{hint}'. Choose one of: {', '.join(sorted(valid_hints))}.")

    # ---- 2. Decode + validate the image (CPU work -> thread pool) --------
    try:
        loaded = await run_in_threadpool(load_image, data)
    except ImageValidationError as exc:
        raise HTTPException(400, str(exc)) from exc

    # ---- 3. Predict -------------------------------------------------------
    try:
        pred = await run_in_threadpool(classifier.predict, loaded, hint)
    except Exception as exc:
        log.exception("Prediction failed")
        raise HTTPException(500, "The disease model failed on this photo. Please try another photo.") from exc

    info = knowledge.disease_info(pred["class_name"])

    # ---- 4. Save a small thumbnail + the scan record ----------------------
    image_file = None
    try:
        settings.upload_dir.mkdir(parents=True, exist_ok=True)
        image_file = f"{uuid.uuid4().hex}.jpg"
        (settings.upload_dir / image_file).write_bytes(thumbnail_jpeg(loaded.image))
    except OSError:
        log.warning("Could not save thumbnail", exc_info=True)
        image_file = None

    scan_id = database.add_scan(
        crop=info["crop"]["en"], disease=info["disease"]["en"], class_name=pred["class_name"],
        is_healthy=pred["is_healthy"], confidence=pred["confidence"], top3=pred["top3"],
        demo_mode=pred["demo_mode"], image_file=image_file, place=place,
    )
    alerts.from_scan(scan_id, pred, info)

    # ---- 5. Friendly warnings ---------------------------------------------
    warnings = []
    if loaded.leaf_fraction < 0.15:
        warnings.append({
            "en": "This photo may not show a leaf clearly. Take a close photo of one leaf.",
            "ta": "இந்தப் புகைப்படத்தில் இலை தெளிவாகத் தெரியாமல் இருக்கலாம். ஒரே இலையை அருகில் படம் எடுக்கவும்.",
        })
    if pred["low_confidence"]:
        warnings.append({
            "en": "The app is not sure. Retake the photo in daylight, one leaf, plain background.",
            "ta": "முடிவு உறுதியாக இல்லை. பகல் வெளிச்சத்தில், ஒரே இலையை, வெற்றுப் பின்னணியில் மீண்டும் படம் எடுக்கவும்.",
        })

    return {
        "scan_id": scan_id,
        "crop": info["crop"],
        "disease": info["disease"],
        "class_name": pred["class_name"],
        "is_healthy": pred["is_healthy"],
        "confidence": pred["confidence"],
        "top3": _localise_top3(pred["top3"]),
        "low_confidence": pred["low_confidence"],
        "demo_mode": pred["demo_mode"],
        "demo_notice": {
            "en": "DEMO MODE: no trained model is loaded. This result is simulated and is NOT a real diagnosis.",
            "ta": "டெமோ முறை: பயிற்சி பெற்ற மாதிரி ஏற்றப்படவில்லை. இந்த முடிவு போலியானது; உண்மையான நோய் கண்டறிதல் அல்ல.",
        } if pred["demo_mode"] else None,
        "treatment": info,
        "safety": knowledge.safety_note(),
        "warnings": warnings,
        "image_url": f"/uploads/{image_file}" if image_file else None,
    }


@router.get("/diseases")
def list_diseases():
    """All diseases KrishiMitra can detect, with bilingual names."""
    return {"diseases": knowledge.list_diseases()}


@router.get("/diseases/{class_name:path}")
def get_disease(class_name: str):
    """Full treatment advice for one class (e.g. Tomato___Early_blight)."""
    if class_name not in knowledge.diseases() or class_name.startswith("_"):
        raise HTTPException(404, f"No disease called '{class_name}'.")
    return {"treatment": knowledge.disease_info(class_name), "safety": knowledge.safety_note()}
