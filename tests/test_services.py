"""Unit tests for the core logic (no web server, model or internet needed).

Run:  pytest -q
"""
import pytest

from app import database
from app.services import knowledge, optimizer
from app.services.classifier import DiseaseClassifier, ImageValidationError, load_image
from app.services.risk import compute_risk
from app.services.weather import parse_forecast
from tests.conftest import make_forecast, make_leaf_jpeg

FIELDS = ["causes", "symptoms", "organic", "chemical", "prevention"]


# ---------------------------------------------------------- knowledge base ----
def test_every_model_class_has_bilingual_advice():
    kb = knowledge.diseases()
    for name in knowledge.default_class_names():
        assert name in kb, f"missing advice for {name}"
        entry = kb[name]
        for key in ("crop", "disease"):
            assert entry[key]["en"] and entry[key]["ta"]
        for field in FIELDS:
            assert entry[field]["en"], f"{name}.{field}.en empty"
            assert len(entry[field]["ta"]) == len(entry[field]["en"]), f"{name}.{field}: EN/TA count differ"


def test_unknown_class_gets_safe_fallback():
    info = knowledge.disease_info("Banana___Sigatoka")
    assert info["type"] == "unknown"
    assert info["organic"]["en"]


# -------------------------------------------------------------- classifier ----
def test_image_validation_rejects_bad_files():
    with pytest.raises(ImageValidationError):
        load_image(b"")
    with pytest.raises(ImageValidationError):
        load_image(b"this is not an image")
    with pytest.raises(ImageValidationError):
        load_image(make_leaf_jpeg(size=32))   # too small


def test_demo_prediction_is_deterministic_and_valid():
    clf = DiseaseClassifier()
    clf.load()  # FORCE_DEMO_MODE=true in tests
    assert clf.demo_mode
    img = load_image(make_leaf_jpeg())
    a, b = clf.predict(img), clf.predict(img)
    assert a == b
    assert len(a["top3"]) == 3
    assert 0 < a["confidence"] <= 1
    assert a["top3"][0]["confidence"] >= a["top3"][1]["confidence"] >= a["top3"][2]["confidence"]


def test_crop_hint_limits_predictions():
    clf = DiseaseClassifier()
    clf.load()
    img = load_image(make_leaf_jpeg())
    res = clf.predict(img, crop_hint="Potato")
    assert all(t["class_name"].startswith("Potato___") for t in res["top3"])


def test_clean_leaf_is_healthy_in_demo_mode():
    clf = DiseaseClassifier()
    clf.load()
    res = clf.predict(load_image(make_leaf_jpeg(spots=False)), crop_hint="Tomato")
    assert res["is_healthy"]


# -------------------------------------------------------------------- risk ----
def test_wet_cool_week_is_high_risk():
    risk = compute_risk(make_forecast("wet"), crop="tomato")
    assert risk["fungal"]["level"] == "High"
    assert risk["blight"]["level"] == "High"
    assert risk["overall"] == "High"
    assert risk["fungal"]["reasons"]["en"] and risk["fungal"]["reasons"]["ta"]


def test_hot_dry_week_is_low_risk():
    risk = compute_risk(make_forecast("dry"))
    assert risk["overall"] == "Low"


def test_parse_open_meteo_response():
    raw = {
        "hourly": {
            "time": [f"2026-12-19T{h:02d}:00" for h in range(24)],
            "relative_humidity_2m": [95] * 8 + [70] * 16,
            "temperature_2m": [20] * 24,
            "precipitation": [0] * 24,
        },
        "daily": {
            "time": ["2026-12-19"], "temperature_2m_max": [28], "temperature_2m_min": [19],
            "precipitation_sum": [6.2], "precipitation_probability_max": [80],
            "et0_fao_evapotranspiration": [3.1], "weather_code": [61],
        },
    }
    days = parse_forecast(raw)
    assert days[0]["humid_hours"] == 8
    assert days[0]["rain_mm"] == 6.2
    assert days[0]["condition"]["en"] == "Rain"


# --------------------------------------------------------------- optimizer ----
def test_optimizer_dry_week_needs_irrigation():
    plan = optimizer.build_plan("tomato", 2, "red", "flowering", make_forecast("dry"))
    assert plan["weather_used"]
    assert plan["water"]["irrigation_days"] >= 1
    assert plan["fertilizer"]["applications"][0]["now"]
    assert plan["savings"]["total_rupees"] >= 0


def test_optimizer_rainy_week_skips_irrigation_and_saves_water():
    plan = optimizer.build_plan("maize", 1, "loamy", "vegetative", make_forecast("wet"))
    assert plan["water"]["irrigation_days"] == 0
    assert plan["water"]["saved_litres"] > 0


def test_optimizer_without_weather_uses_defaults():
    plan = optimizer.build_plan("paddy", 1.5, "clay", "initial", None)
    assert plan["weather_used"] is False
    assert plan["weather_note"]["en"]


def test_optimizer_rejects_bad_input():
    with pytest.raises(ValueError):
        optimizer.build_plan("mango", 1, "red", "initial")
    with pytest.raises(ValueError):
        optimizer.build_plan("tomato", 0, "red", "initial")


def test_black_soil_reduces_potash():
    red = optimizer.build_plan("cotton", 1, "red", "initial", make_forecast("dry"))
    black = optimizer.build_plan("cotton", 1, "black", "initial", make_forecast("dry"))
    assert black["fertilizer"]["season_npk_kg_per_ha"]["K2O"] < red["fertilizer"]["season_npk_kg_per_ha"]["K2O"]


# ---------------------------------------------------------------- database ----
def test_scan_history_and_trend():
    sid = database.add_scan(crop="Tomato", disease="Early blight", class_name="Tomato___Early_blight",
                            is_healthy=False, confidence=0.9, top3=[], demo_mode=True,
                            image_file=None, place="Test")
    database.add_scan(crop="Tomato", disease="Healthy", class_name="Tomato___healthy",
                      is_healthy=True, confidence=0.95, top3=[], demo_mode=True,
                      image_file=None, place="Test")
    assert database.get_scan(sid)["disease"] == "Early blight"
    trend = database.health_trend()
    assert trend and trend[-1]["total"] >= 2
    assert database.scan_stats()["total_scans"] >= 2


def test_alerts_dedupe_and_dismiss():
    for _ in range(2):
        database.upsert_alert(alert_key="test:1", kind="weather", level="High",
                              title_en="t", title_ta="t", message_en="m", message_ta="m")
    found = [a for a in database.list_active_alerts() if a["alert_key"] == "test:1"]
    assert len(found) == 1
    assert database.dismiss_alert(found[0]["id"])
    assert not [a for a in database.list_active_alerts() if a["alert_key"] == "test:1"]
