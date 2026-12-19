"""Loads the bilingual knowledge base (diseases, crops, soils, locations).

Files live in app/data and are read once, then cached in memory.
"""
from __future__ import annotations

import json
from functools import lru_cache
from typing import Any

from app.config import settings


def _load(name: str) -> Any:
    path = settings.data_dir / name
    with path.open(encoding="utf-8") as f:
        return json.load(f)


@lru_cache(maxsize=1)
def diseases() -> dict[str, Any]:
    return _load("diseases.json")


@lru_cache(maxsize=1)
def crop_data() -> dict[str, Any]:
    return _load("crops.json")


@lru_cache(maxsize=1)
def locations() -> list[dict[str, Any]]:
    return _load("locations.json")


@lru_cache(maxsize=1)
def default_class_names() -> list[str]:
    return _load("class_names.json")


def safety_note() -> dict[str, str]:
    return diseases()["_meta"]["safety"]


def parse_class_name(class_name: str) -> tuple[str, str]:
    """Split a PlantVillage folder name like 'Tomato___Early_blight' into (crop, disease)."""
    if "___" in class_name:
        crop, disease = class_name.split("___", 1)
    else:
        crop, disease = class_name, "unknown"
    crop = crop.replace("_(maize)", "").replace(",_bell", " (bell)").replace("_", " ").strip()
    disease = disease.replace("_", " ").strip()
    return crop, disease


def disease_info(class_name: str) -> dict[str, Any]:
    """Return treatment info for a class. Unknown classes get a safe generic entry,
    so a model trained on extra classes never crashes the app."""
    kb = diseases()
    if class_name in kb and not class_name.startswith("_"):
        return {"class_name": class_name, **kb[class_name]}

    crop, disease = parse_class_name(class_name)
    healthy = "healthy" in class_name.lower()
    return {
        "class_name": class_name,
        "crop": {"en": crop, "ta": crop},
        "disease": {"en": "Healthy" if healthy else disease, "ta": "ஆரோக்கியமானது" if healthy else disease},
        "pathogen": "-",
        "type": "healthy" if healthy else "unknown",
        "severity": "none" if healthy else "unknown",
        "causes": {"en": ["Detailed advice for this class is not in the database yet."],
                   "ta": ["இந்த வகைக்கான விரிவான ஆலோசனை இன்னும் தரவுத்தளத்தில் இல்லை."]},
        "symptoms": {"en": ["-"], "ta": ["-"]},
        "organic": {"en": ["Show the leaf to your nearest Krishi Vigyan Kendra (KVK)."],
                    "ta": ["அருகிலுள்ள வேளாண் அறிவியல் நிலையத்தில் (KVK) இலையைக் காட்டவும்."]},
        "chemical": {"en": ["Do not spray until the problem is confirmed."],
                     "ta": ["பிரச்சினை உறுதியாகும் வரை மருந்து தெளிக்க வேண்டாம்."]},
        "prevention": {"en": ["Scan again with a clear photo of a single leaf."],
                       "ta": ["ஒரே இலையின் தெளிவான புகைப்படத்துடன் மீண்டும் ஸ்கேன் செய்யவும்."]},
    }


def list_diseases() -> list[dict[str, Any]]:
    kb = diseases()
    return [
        {"class_name": k, "crop": v["crop"], "disease": v["disease"], "type": v["type"],
         "severity": v["severity"]}
        for k, v in kb.items() if not k.startswith("_")
    ]


def scan_crop_options() -> list[dict[str, Any]]:
    """Crops the disease model knows about (used for the optional 'crop hint')."""
    seen: dict[str, dict[str, Any]] = {}
    for k, v in diseases().items():
        if k.startswith("_"):
            continue
        prefix = k.split("___", 1)[0]
        seen.setdefault(prefix, {"id": prefix, "name": v["crop"]})
    return list(seen.values())
