"""7-day forecast + fungal / late blight risk, and place search."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.concurrency import run_in_threadpool

from app.config import settings
from app.services import alerts, knowledge
from app.services import weather as weather_service
from app.services.risk import compute_risk
from app.services.weather import WeatherError

router = APIRouter(prefix="/api", tags=["Weather & risk"])


@router.get("/weather/risk")
async def weather_risk(
    lat: float = Query(settings.default_lat, ge=-90, le=90),
    lon: float = Query(settings.default_lon, ge=-180, le=180),
    place: Optional[str] = Query(None, max_length=80),
    crop: Optional[str] = Query(None, max_length=40, description="e.g. tomato, potato"),
):
    """Forecast for the next 7 days with a Low/Medium/High disease risk and the reasons."""
    try:
        forecast = await run_in_threadpool(weather_service.get_forecast, lat, lon, 7)
    except WeatherError as exc:
        raise HTTPException(503, f"{exc} Please try again in a few minutes.") from exc

    risk = compute_risk(forecast, crop)
    place_name = place or f"{lat:.2f}, {lon:.2f}"
    alerts.from_weather_risk(risk, place_name, lat, lon, forecast[0]["date"])
    return {"place": place_name, "lat": lat, "lon": lon, "forecast": forecast, "risk": risk}


@router.get("/geocode")
async def geocode(q: str = Query(..., min_length=2, max_length=80)):
    """Search a village / town / district name."""
    try:
        results = await run_in_threadpool(weather_service.geocode, q)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except WeatherError as exc:
        raise HTTPException(503, str(exc)) from exc
    return {"results": results}


@router.get("/locations")
def locations():
    """Preset Tamil Nadu district locations (work even if place search is down)."""
    return {"locations": knowledge.locations()}
