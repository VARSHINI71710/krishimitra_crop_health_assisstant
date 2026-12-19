"""Water schedule + fertilizer plan + estimated savings."""
from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool

from app import database
from app.config import settings
from app.schemas import OptimizeRequest
from app.services import optimizer
from app.services import weather as weather_service
from app.services.weather import WeatherError

router = APIRouter(prefix="/api", tags=["Resource optimizer"])
log = logging.getLogger("krishimitra.optimizer")


@router.post("/optimize")
async def optimize(req: OptimizeRequest):
    try:
        optimizer.validate_inputs(req.crop, req.acres, req.soil, req.stage)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

    forecast = None
    if req.use_weather:
        lat = req.lat if req.lat is not None else settings.default_lat
        lon = req.lon if req.lon is not None else settings.default_lon
        try:
            forecast = await run_in_threadpool(weather_service.get_forecast, lat, lon, 7)
        except WeatherError:
            # The plan still works with typical values; the response says so.
            log.warning("Weather unavailable; planning with default values")

    plan = optimizer.build_plan(req.crop, req.acres, req.soil, req.stage, forecast, req.place)
    plan["plan_id"] = database.add_plan(
        crop=req.crop, acres=req.acres, soil=req.soil, stage=req.stage,
        summary={
            "crop_name": plan["inputs"]["crop_name"],
            "irrigation_days": plan["water"]["irrigation_days"],
            "total_litres": plan["water"]["total_litres"],
            "saved_litres": plan["water"]["saved_litres"],
            "total_rupees": plan["savings"]["total_rupees"],
        },
    )
    return plan
