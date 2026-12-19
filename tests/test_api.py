"""End-to-end API tests using FastAPI's TestClient.

Weather calls are replaced with a fake forecast, so no internet is needed.
Run:  pytest -q
"""
import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.services import weather as weather_service  # noqa: E402
from tests.conftest import make_forecast, make_leaf_jpeg  # noqa: E402


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(weather_service, "get_forecast", lambda lat, lon, days=7: make_forecast("wet"))
    with TestClient(app) as c:
        yield c


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["model"]["demo_mode"] is True


def test_options(client):
    data = client.get("/api/options").json()
    assert {"optimizer_crops", "soils", "stages", "scan_crops", "locations"} <= data.keys()


def test_predict_flow(client):
    files = {"file": ("leaf.jpg", make_leaf_jpeg(), "image/jpeg")}
    r = client.post("/api/predict", files=files, data={"crop_hint": "Tomato", "place": "Salem"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["demo_mode"] is True and body["demo_notice"]
    assert len(body["top3"]) == 3
    assert body["treatment"]["organic"]["ta"]
    assert body["crop"]["en"] == "Tomato"


def test_predict_rejects_non_image(client):
    files = {"file": ("notes.txt", b"hello", "text/plain")}
    assert client.post("/api/predict", files=files).status_code == 415
    files = {"file": ("fake.jpg", b"not really a jpeg", "image/jpeg")}
    assert client.post("/api/predict", files=files).status_code == 400


def test_predict_rejects_unknown_crop_hint(client):
    files = {"file": ("leaf.jpg", make_leaf_jpeg(), "image/jpeg")}
    assert client.post("/api/predict", files=files, data={"crop_hint": "Mango"}).status_code == 422


def test_weather_risk_creates_alert(client):
    r = client.get("/api/weather/risk", params={"lat": 11.41, "lon": 76.69, "place": "Ooty", "crop": "potato"})
    assert r.status_code == 200
    assert r.json()["risk"]["overall"] == "High"
    alerts = client.get("/api/dashboard").json()["alerts"]
    assert any("Ooty" in a["title_en"] for a in alerts)


def test_weather_bad_coordinates(client):
    assert client.get("/api/weather/risk", params={"lat": 200, "lon": 0}).status_code == 422


def test_optimize(client):
    payload = {"crop": "tomato", "acres": 2, "soil": "red", "stage": "vegetative",
               "lat": 11.0, "lon": 77.0, "place": "Coimbatore"}
    r = client.post("/api/optimize", json=payload)
    assert r.status_code == 200, r.text
    plan = r.json()
    assert len(plan["water"]["days"]) == 7
    assert plan["fertilizer"]["applications"]
    assert "plan_id" in plan


def test_optimize_validation(client):
    r = client.post("/api/optimize", json={"crop": "tomato", "acres": -1, "soil": "red", "stage": "initial"})
    assert r.status_code == 422
    r = client.post("/api/optimize", json={"crop": "mango", "acres": 1, "soil": "red", "stage": "initial"})
    assert r.status_code == 422


def test_dashboard_and_delete(client):
    files = {"file": ("leaf.jpg", make_leaf_jpeg(), "image/jpeg")}
    sid = client.post("/api/predict", files=files).json()["scan_id"]
    dash = client.get("/api/dashboard").json()
    assert dash["stats"]["total_scans"] >= 1 and dash["trend"]
    assert client.delete(f"/api/scans/{sid}").status_code == 200
    assert client.get(f"/api/scans/{sid}").status_code == 404


def test_app_files_for_install_and_offline(client):
    """The web app can be installed (manifest + icons) and works offline (service worker)."""
    manifest = client.get("/manifest.json")
    assert manifest.status_code == 200
    data = manifest.json()
    assert data["display"] == "standalone" and len(data["icons"]) >= 2
    for icon in data["icons"]:
        assert client.get(icon["src"]).status_code == 200
    assert client.get("/sw.js").status_code == 200
    assert client.get("/js/features.js").status_code == 200
    home = client.get("/")
    assert home.headers.get("cache-control") == "no-cache"   # browsers always get the newest files
    page = home.text
    assert 'data-layout="mobile"' in page and 'data-layout="desktop"' in page
