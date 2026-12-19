"""Weather data from the free Open-Meteo API (no API key needed).

Uses only the standard library (urllib) so there is no extra dependency.
Forecasts are cached in memory for WEATHER_CACHE_MINUTES.
"""
from __future__ import annotations

import json
import logging
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from typing import Any

from app.config import settings

log = logging.getLogger("krishimitra.weather")

HOURLY_VARS = "temperature_2m,relative_humidity_2m,precipitation"
DAILY_VARS = ("temperature_2m_max,temperature_2m_min,precipitation_sum,"
              "precipitation_probability_max,et0_fao_evapotranspiration,weather_code")

# WMO weather codes -> short bilingual text + emoji for the UI
_WEATHER_CODES: list[tuple[range, str, str, str]] = [
    (range(0, 1), "Clear sky", "தெளிவான வானம்", "☀️"),
    (range(1, 4), "Partly cloudy", "ஓரளவு மேகமூட்டம்", "⛅"),
    (range(45, 49), "Fog", "மூடுபனி", "🌫️"),
    (range(51, 58), "Drizzle", "தூறல்", "🌦️"),
    (range(61, 68), "Rain", "மழை", "🌧️"),
    (range(71, 78), "Snow", "பனிப்பொழிவு", "❄️"),
    (range(80, 83), "Rain showers", "மழைச் சாரல்", "🌧️"),
    (range(95, 100), "Thunderstorm", "இடியுடன் மழை", "⛈️"),
]


class WeatherError(RuntimeError):
    """Raised when the forecast cannot be fetched or parsed."""


_cache: dict[str, tuple[float, Any]] = {}
_cache_lock = threading.Lock()


def _http_get_json(url: str, params: dict[str, Any]) -> Any:
    full = f"{url}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(full, headers={"User-Agent": "KrishiMitra/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=settings.weather_timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise WeatherError(f"Weather service returned HTTP {exc.code}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise WeatherError("Could not reach the weather service. Check the internet connection.") from exc
    except json.JSONDecodeError as exc:
        raise WeatherError("Weather service sent an invalid response.") from exc


def describe_code(code: int | None) -> dict[str, str]:
    if code is not None:
        for rng, en, ta, icon in _WEATHER_CODES:
            if int(code) in rng:
                return {"en": en, "ta": ta, "icon": icon}
    return {"en": "Cloudy", "ta": "மேகமூட்டம்", "icon": "☁️"}


def _num(values: list[Any], i: int, default: float = 0.0) -> float:
    try:
        v = values[i]
        return float(v) if v is not None else default
    except (IndexError, TypeError, ValueError):
        return default


def parse_forecast(raw: dict[str, Any]) -> list[dict[str, Any]]:
    """Turn the Open-Meteo JSON into one clean record per day.

    Besides the daily values, we compute from hourly data:
      * humid_hours: hours with relative humidity >= 90% (a proxy for leaf wetness)
      * rh_mean / rh_max: daily mean and max humidity
    """
    try:
        hourly, daily = raw["hourly"], raw["daily"]
        h_time = hourly["time"]
        h_rh = hourly["relative_humidity_2m"]
        h_temp = hourly["temperature_2m"]
    except (KeyError, TypeError) as exc:
        raise WeatherError("Weather data is incomplete.") from exc

    per_day: dict[str, dict[str, list[float]]] = defaultdict(lambda: {"rh": [], "t": []})
    for i, ts in enumerate(h_time):
        day = str(ts)[:10]
        if h_rh[i] is not None:
            per_day[day]["rh"].append(float(h_rh[i]))
        if h_temp[i] is not None:
            per_day[day]["t"].append(float(h_temp[i]))

    days = []
    for i, date in enumerate(daily.get("time", [])):
        rh = per_day[date]["rh"]
        temps = per_day[date]["t"]
        tmax = _num(daily.get("temperature_2m_max", []), i)
        tmin = _num(daily.get("temperature_2m_min", []), i)
        code = daily.get("weather_code", [None] * (i + 1))[i]
        days.append({
            "date": date,
            "tmax": round(tmax, 1),
            "tmin": round(tmin, 1),
            "tmean": round(sum(temps) / len(temps), 1) if temps else round((tmax + tmin) / 2, 1),
            "rain_mm": round(_num(daily.get("precipitation_sum", []), i), 1),
            "rain_prob": int(_num(daily.get("precipitation_probability_max", []), i)),
            "et0_mm": round(_num(daily.get("et0_fao_evapotranspiration", []), i, 5.0), 2),
            "rh_mean": round(sum(rh) / len(rh), 1) if rh else 0.0,
            "rh_max": round(max(rh), 1) if rh else 0.0,
            "humid_hours": sum(1 for x in rh if x >= 90),
            "condition": describe_code(code),
        })
    if not days:
        raise WeatherError("Weather service returned no forecast days.")
    return days


def validate_coords(lat: float, lon: float) -> None:
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("Latitude must be between -90 and 90 and longitude between -180 and 180.")


def get_forecast(lat: float, lon: float, days: int = 7) -> list[dict[str, Any]]:
    """7-day forecast for a location, cached."""
    validate_coords(lat, lon)
    key = f"{round(lat, 2)}:{round(lon, 2)}:{days}"
    now = time.time()
    with _cache_lock:
        hit = _cache.get(key)
        if hit and now - hit[0] < settings.weather_cache_minutes * 60:
            return hit[1]

    raw = _http_get_json(settings.open_meteo_url, {
        "latitude": round(lat, 4),
        "longitude": round(lon, 4),
        "hourly": HOURLY_VARS,
        "daily": DAILY_VARS,
        "timezone": "auto",
        "forecast_days": days,
    })
    forecast = parse_forecast(raw)
    with _cache_lock:
        _cache[key] = (now, forecast)
    return forecast


def geocode(query: str, count: int = 5) -> list[dict[str, Any]]:
    """Find places by name (village, town, district) using Open-Meteo geocoding."""
    query = query.strip()
    if len(query) < 2:
        raise ValueError("Please type at least 2 letters of the place name.")
    raw = _http_get_json(settings.open_meteo_geocode_url, {
        "name": query[:80], "count": count, "language": "en", "format": "json",
    })
    results = []
    for r in raw.get("results", []) or []:
        results.append({
            "name": r.get("name"),
            "admin1": r.get("admin1"),
            "country": r.get("country"),
            "lat": r.get("latitude"),
            "lon": r.get("longitude"),
        })
    # Show Indian (and Tamil Nadu) results first
    results.sort(key=lambda x: (x["country"] != "India", x["admin1"] != "Tamil Nadu"))
    return results


def clear_cache() -> None:
    with _cache_lock:
        _cache.clear()
