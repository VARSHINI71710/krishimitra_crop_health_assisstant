"""Shared test setup.

Environment variables are set BEFORE the app is imported, so tests use a
temporary database and always run in demo mode (no model or internet needed).
"""
import io
import os
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

import pytest

_TMP = Path(tempfile.mkdtemp(prefix="krishimitra_test_"))
os.environ["DATABASE_PATH"] = str(_TMP / "test.db")
os.environ["UPLOAD_DIR"] = str(_TMP / "uploads")
os.environ["FORCE_DEMO_MODE"] = "true"

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def make_leaf_jpeg(spots: bool = True, size: int = 256) -> bytes:
    """A synthetic green 'leaf' photo, optionally with brown disease spots."""
    from PIL import Image, ImageDraw

    img = Image.new("RGB", (size, size), (235, 235, 230))
    draw = ImageDraw.Draw(img)
    m = size // 12
    draw.ellipse((m, 2 * m, size - m, size - 2 * m), fill=(60, 150, 50))
    if spots and size >= 200:
        for x, y in [(80, 100), (150, 120), (110, 170), (170, 80), (95, 140)]:
            draw.ellipse((x, y, x + 22, y + 22), fill=(120, 80, 30))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


def make_forecast(kind: str = "wet", days: int = 7) -> list[dict]:
    """Synthetic parsed forecast. kind: 'wet' (cool, humid, rainy) or 'dry'."""
    start = date.today()
    out = []
    for i in range(days):
        if kind == "wet":
            d = dict(tmax=24.0, tmin=16.0, tmean=20.0, rain_mm=12.0, rain_prob=90,
                     et0_mm=2.5, rh_mean=92.0, rh_max=99.0, humid_hours=14)
        else:
            d = dict(tmax=36.0, tmin=25.0, tmean=31.0, rain_mm=0.0, rain_prob=5,
                     et0_mm=6.0, rh_mean=50.0, rh_max=70.0, humid_hours=0)
        d["date"] = (start + timedelta(days=i)).isoformat()
        d["condition"] = {"en": "Test", "ta": "சோதனை", "icon": "☁️"}
        out.append(d)
    return out


@pytest.fixture
def leaf_jpeg() -> bytes:
    return make_leaf_jpeg()


@pytest.fixture(autouse=True, scope="session")
def _init_db():
    from app import database
    database.init_db()
    yield
