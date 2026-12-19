"""Creates dashboard alerts from weather risk and disease scans."""
from __future__ import annotations

from typing import Any

from app import database
from app.services import knowledge


def from_weather_risk(risk: dict[str, Any], place: str, lat: float, lon: float,
                      first_date: str) -> None:
    """Store an alert when fungal or blight risk is Medium or High."""
    loc_key = f"{round(lat, 1)}:{round(lon, 1)}"
    for kind, title_en, title_ta in (
        ("fungal", "Fungal disease risk", "பூஞ்சை நோய் அபாயம்"),
        ("blight", "Late blight risk", "பின் கருகல் நோய் அபாயம்"),
    ):
        part = risk[kind]
        if part["level"] == "Low":
            continue
        database.upsert_alert(
            alert_key=f"weather:{kind}:{loc_key}:{first_date}",
            kind="weather",
            level=part["level"],
            title_en=f"{title_en}: {part['level']} ({place})",
            title_ta=f"{title_ta}: {part['level_ta']} ({place})",
            message_en=" ".join(part["reasons"]["en"][:2] + risk["advice"]["en"][:1]),
            message_ta=" ".join(part["reasons"]["ta"][:2] + risk["advice"]["ta"][:1]),
        )


def from_scan(scan_id: int, prediction: dict[str, Any], info: dict[str, Any]) -> None:
    """Store an alert when a confident, real (non-demo) scan finds a disease."""
    if prediction["is_healthy"] or prediction["low_confidence"]:
        return
    level = "High" if info.get("severity") == "high" else "Medium"
    demo = " [DEMO]" if prediction["demo_mode"] else ""
    crop, disease = info["crop"], info["disease"]
    first_action_en = (info.get("organic", {}).get("en") or [""])[0]
    first_action_ta = (info.get("organic", {}).get("ta") or [""])[0]
    database.upsert_alert(
        alert_key=f"scan:{scan_id}",
        kind="disease",
        level=level,
        title_en=f"{disease['en']} found on {crop['en']}{demo}",
        title_ta=f"{crop['ta']} பயிரில் {disease['ta']} கண்டறியப்பட்டது{demo}",
        message_en=f"Confidence {prediction['confidence']:.0%}. First step: {first_action_en}",
        message_ta=f"நம்பகத்தன்மை {prediction['confidence']:.0%}. முதல் படி: {first_action_ta}",
    )


def safety_note() -> dict[str, str]:
    return knowledge.safety_note()
