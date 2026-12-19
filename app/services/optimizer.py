"""Rule-based resource optimizer: water schedule + NPK fertilizer plan + savings.

Water: a 7-day soil water balance (simplified FAO-56 method)
    crop water use  ETc = Kc(stage) x ET0(forecast)
    effective rain  = 80% of daily rain when rain >= 5 mm, else 0
    The soil can supply water until the "readily available water" (RAW) is used:
        TAW = available water of the soil (mm per m) x root depth (m)
        RAW = p x TAW              (p = crop's allowed depletion fraction)
    Irrigate when depletion reaches RAW, unless good rain is expected tomorrow.
    Paddy is handled as a ponded field (alternate wetting and drying, 5 cm refill).

Fertilizer: state blanket NPK recommendation (kg/ha) split by growth stage,
converted to DAP, urea and MOP, with a rain-aware application day.

Savings: compared with a common fixed habit (e.g. flood every N days, and
about 30% extra urea, 10% extra DAP). These are estimates, clearly labelled.
"""
from __future__ import annotations

import math
from datetime import date, timedelta
from typing import Any

from app.config import settings
from app.services import knowledge

ACRE_TO_HA = 0.404686
LITRES_PER_MM_PER_ACRE = 4046.86          # 1 mm of water on 1 acre
APPLICATION_EFFICIENCY = 0.75             # share of applied water that reaches roots (furrow/basin)
PADDY_POND_MM = 50                        # refill depth for paddy (5 cm)
STAGE_ORDER = ["initial", "vegetative", "flowering", "maturity"]
BAG_KG = {"urea": 45, "dap": 50, "mop": 50}
FARMER_HABIT = {"urea": 1.30, "dap": 1.10, "mop": 1.00}   # typical over-use factors


def _round(x: float, n: int = 1) -> float:
    return round(float(x), n)


def default_forecast(days: int = 7) -> list[dict[str, Any]]:
    """Used when live weather is unavailable: typical Tamil Nadu values, no rain."""
    today = date.today()
    return [{
        "date": (today + timedelta(days=i)).isoformat(),
        "et0_mm": 5.0, "rain_mm": 0.0, "rain_prob": 0,
        "tmax": 32.0, "tmin": 23.0, "tmean": 27.5, "rh_mean": 70.0, "rh_max": 85.0, "humid_hours": 0,
    } for i in range(days)]


def effective_rain(rain_mm: float) -> float:
    return 0.0 if rain_mm < 5 else 0.8 * rain_mm


def validate_inputs(crop: str, acres: float, soil: str, stage: str) -> None:
    data = knowledge.crop_data()
    if crop not in data["crops"]:
        raise ValueError(f"Unknown crop '{crop}'. Choose one of: {', '.join(data['crops'])}.")
    if soil not in data["soils"]:
        raise ValueError(f"Unknown soil type '{soil}'. Choose one of: {', '.join(data['soils'])}.")
    if stage not in data["stages"]:
        raise ValueError(f"Unknown growth stage '{stage}'. Choose one of: {', '.join(data['stages'])}.")
    if not (isinstance(acres, (int, float)) and math.isfinite(acres) and 0.05 <= acres <= 100):
        raise ValueError("Field size must be between 0.05 and 100 acres.")


# ------------------------------------------------------------------ water ----
def water_schedule(crop: str, acres: float, soil: str, stage: str,
                   forecast: list[dict[str, Any]]) -> dict[str, Any]:
    data = knowledge.crop_data()
    c, s, st = data["crops"][crop], data["soils"][soil], data["stages"][stage]
    kc = c["kc"][stage]
    ponded = bool(c.get("ponded"))

    if ponded:
        taw = None
        raw = float(PADDY_POND_MM)
        extra_loss = float(s["percolation_mm"])      # water lost downward each day
    else:
        root_m = max(0.15, c["max_root_m"] * st["root_factor"])
        taw = s["awc_mm_per_m"] * root_m
        raw = c["p"] * taw
        extra_loss = 0.0

    depletion = raw * 0.5          # assume the field was watered a few days ago
    days_out = []
    for i, d in enumerate(forecast):
        etc = kc * d["et0_mm"] + extra_loss
        eff = effective_rain(d["rain_mm"])
        depletion = max(0.0, depletion + etc - eff)

        irrigate, net_mm = False, 0.0
        note = {"en": "No irrigation needed today.", "ta": "இன்று பாசனம் தேவையில்லை."}
        if eff > 0 and depletion == 0:
            note = {"en": "Rain will fill the soil. Do not irrigate.",
                    "ta": "மழை மண்ணை நிரப்பும். பாசனம் செய்ய வேண்டாம்."}
        if depletion >= raw:
            nxt = forecast[i + 1] if i + 1 < len(forecast) else None
            rain_tomorrow = effective_rain(nxt["rain_mm"]) if nxt else 0.0
            not_stressed = ponded or depletion < 0.8 * (taw or raw)
            if nxt and nxt.get("rain_prob", 0) >= 60 and rain_tomorrow >= 0.5 * depletion and not_stressed:
                note = {"en": f"Soil is drying, but about {nxt['rain_mm']:.0f} mm rain is likely tomorrow. Wait.",
                        "ta": f"மண் காய்கிறது, ஆனால் நாளை சுமார் {nxt['rain_mm']:.0f} மி.மீ மழை வர வாய்ப்பு உள்ளது. காத்திருக்கவும்."}
            else:
                irrigate, net_mm = True, depletion
                depletion = 0.0
                if ponded:
                    note = {"en": "Field water has gone down. Refill to about 5 cm (alternate wetting and drying).",
                            "ta": "வயலில் நீர் வற்றியுள்ளது. சுமார் 5 செ.மீ வரை நீர் நிரப்பவும் (மாற்று நனைத்தல் உலர்த்தல் முறை)."}
                else:
                    note = {"en": "Irrigate today, preferably in the early morning.",
                            "ta": "இன்று பாசனம் செய்யவும், அதிகாலையில் செய்வது நல்லது."}

        gross_mm = net_mm / APPLICATION_EFFICIENCY if irrigate else 0.0
        litres = gross_mm * LITRES_PER_MM_PER_ACRE * acres
        days_out.append({
            "date": d["date"],
            "et0_mm": _round(d["et0_mm"], 2),
            "rain_mm": _round(d["rain_mm"]),
            "crop_water_use_mm": _round(etc, 2),
            "irrigate": irrigate,
            "depth_mm": _round(gross_mm),
            "litres": int(round(litres, -2)),
            "pump_hours": _round(litres / settings.pump_flow_lph, 1) if litres else 0.0,
            "note": note,
        })

    plan_litres = sum(d["litres"] for d in days_out)
    # Fair comparison: water the soil still "owes" at the end of the week counts as used,
    # so the plan never looks better just because irrigation falls after day 7.
    start_depletion = raw * 0.5
    carry_over_mm = max(0.0, depletion - start_depletion) / APPLICATION_EFFICIENCY
    plan_litres_fair = plan_litres + carry_over_mm * LITRES_PER_MM_PER_ACRE * acres

    # Baseline: fixed traditional habit, irrigating regardless of rain
    b = c["baseline"]
    baseline_events = sum(1 for i in range(len(forecast)) if i % b["interval_days"] == 0)
    baseline_litres = int(round(baseline_events * b["depth_mm"] * LITRES_PER_MM_PER_ACRE * acres, -2))
    saved = int(round(baseline_litres - plan_litres_fair, -2))
    pump_hours_saved = saved / settings.pump_flow_lph

    return {
        "kc": kc,
        "readily_available_water_mm": _round(raw),
        "days": days_out,
        "irrigation_days": sum(1 for d in days_out if d["irrigate"]),
        "total_litres": plan_litres,
        "baseline_litres": baseline_litres,
        "baseline_description": {
            "en": f"Usual habit: {b['depth_mm']} mm every {b['interval_days']} days, even when it rains.",
            "ta": f"வழக்கமான முறை: மழை பெய்தாலும் {b['interval_days']} நாட்களுக்கு ஒருமுறை {b['depth_mm']} மி.மீ.",
        },
        "saved_litres": saved,
        "saved_pct": _round(100 * saved / baseline_litres, 1) if baseline_litres else 0.0,
        "pump_hours_saved": _round(pump_hours_saved, 1),
        "rupees_saved": int(round(max(0.0, pump_hours_saved) * settings.pump_cost_per_hour)),
    }


# ------------------------------------------------------------- fertilizer ----
def _products(n_kg: float, p_kg: float, k_kg: float) -> dict[str, float]:
    """Convert nutrient kg (N, P2O5, K2O) to fertilizer product kg."""
    dap = p_kg / 0.46 if p_kg > 0 else 0.0
    urea = max(0.0, n_kg - dap * 0.18) / 0.46
    mop = k_kg / 0.60 if k_kg > 0 else 0.0
    return {"urea": urea, "dap": dap, "mop": mop}


def _cost(products: dict[str, float], factor: dict[str, float] | None = None) -> float:
    price = {"urea": settings.price_urea_per_kg, "dap": settings.price_dap_per_kg,
             "mop": settings.price_mop_per_kg}
    factor = factor or {}
    return sum(kg * factor.get(name, 1.0) * price[name] for name, kg in products.items())


def _best_application_day(forecast: list[dict[str, Any]]) -> dict[str, str]:
    for i, d in enumerate(forecast):
        nxt = forecast[i + 1] if i + 1 < len(forecast) else {"rain_mm": 0.0}
        if d["rain_mm"] < 10 and nxt["rain_mm"] < 10:
            label = "today" if i == 0 else d["date"]
            label_ta = "இன்று" if i == 0 else d["date"]
            return {"date": d["date"],
                    "en": f"Best day to apply: {label} (no heavy rain to wash the fertilizer away).",
                    "ta": f"உரம் இட ஏற்ற நாள்: {label_ta} (உரத்தை அடித்துச் செல்லும் கனமழை இல்லை)."}
    return {"date": "", "en": "Heavy rain all week: wait until the rain stops before applying fertilizer.",
            "ta": "வாரம் முழுவதும் கனமழை: மழை நின்ற பிறகு உரம் இடவும்."}


def fertilizer_plan(crop: str, acres: float, soil: str, stage: str,
                    forecast: list[dict[str, Any]]) -> dict[str, Any]:
    data = knowledge.crop_data()
    c, s = data["crops"][crop], data["soils"][soil]
    split = data["fertilizer_split"]
    ha = acres * ACRE_TO_HA
    n_ha, p_ha, k_ha = c["npk"]
    k_ha = k_ha * s["k_factor"]

    names = {"urea": ("Urea (46% N)", "யூரியா (46% தழைச்சத்து)"),
             "dap": ("DAP (18-46-0)", "டி.ஏ.பி (18-46-0)"),
             "mop": ("MOP / Potash (60% K2O)", "எம்.ஓ.பி / பொட்டாஷ் (60% சாம்பல் சத்து)")}

    applications = []
    plan_cost = baseline_cost = 0.0
    timing = _best_application_day(forecast)
    for st in STAGE_ORDER[STAGE_ORDER.index(stage):]:
        frac = split[st]
        n, p, k = n_ha * frac["N"] * ha, p_ha * frac["P"] * ha, k_ha * frac["K"] * ha
        if n + p + k <= 0:
            continue
        prods = _products(n, p, k)
        cost = _cost(prods)
        plan_cost += cost
        baseline_cost += _cost(prods, FARMER_HABIT)
        is_now = st == stage
        applications.append({
            "stage": st,
            "stage_name": data["stages"][st]["name"],
            "now": is_now,
            "when": timing if is_now else {
                "date": "", "en": f"Apply at the {data['stages'][st]['name']['en'].lower()} stage.",
                "ta": f"{data['stages'][st]['name']['ta']} நிலையில் இடவும்."},
            "nutrients_kg": {"N": _round(n), "P2O5": _round(p), "K2O": _round(k)},
            "products": [
                {"id": key, "name": {"en": names[key][0], "ta": names[key][1]},
                 "kg": _round(kg), "bags": _round(kg / BAG_KG[key], 1)}
                for key, kg in prods.items() if kg > 0.05
            ],
            "cost_rupees": int(round(cost)),
        })

    notes_en, notes_ta = [], []
    if stage != "initial":
        notes_en.append("If you did not apply the basal dose (DAP) at sowing, apply it together with the current dose.")
        notes_ta.append("விதைப்பின் போது அடியுரம் (டி.ஏ.பி) இடவில்லை என்றால், தற்போதைய அளவுடன் சேர்த்து இடவும்.")
    if soil == "sandy":
        notes_en.append("Sandy soil: split each nitrogen (urea) dose into two, 10-15 days apart.")
        notes_ta.append("மணல் மண்: ஒவ்வொரு யூரியா அளவையும் 10-15 நாள் இடைவெளியில் இரண்டாகப் பிரித்து இடவும்.")
    if not applications:
        notes_en.append("The crop is maturing: no more fertilizer is needed this season.")
        notes_ta.append("பயிர் முதிர்ச்சி அடைகிறது: இந்தப் பருவத்தில் இனி உரம் தேவையில்லை.")
    notes_en.append("Apply fertilizer on moist soil and give a light irrigation afterwards.")
    notes_ta.append("ஈரமான மண்ணில் உரம் இட்டு, பின் லேசான பாசனம் செய்யவும்.")
    notes_en.append("A Soil Health Card test gives the most accurate dose for your field.")
    notes_ta.append("மண் வள அட்டை பரிசோதனை உங்கள் வயலுக்கு மிகத் துல்லியமான அளவைத் தரும்.")

    return {
        "season_npk_kg_per_ha": {"N": n_ha, "P2O5": p_ha, "K2O": _round(k_ha)},
        "applications": applications,
        "plan_cost_rupees": int(round(plan_cost)),
        "baseline_cost_rupees": int(round(baseline_cost)),
        "rupees_saved": int(round(baseline_cost - plan_cost)),
        "notes": {"en": notes_en, "ta": notes_ta},
    }


# ------------------------------------------------------------------- main ----
def build_plan(crop: str, acres: float, soil: str, stage: str,
               forecast: list[dict[str, Any]] | None = None,
               place: str | None = None) -> dict[str, Any]:
    validate_inputs(crop, acres, soil, stage)
    data = knowledge.crop_data()
    weather_used = bool(forecast)
    forecast = forecast or default_forecast()

    water = water_schedule(crop, acres, soil, stage, forecast)
    fert = fertilizer_plan(crop, acres, soil, stage, forecast)
    total = max(0, water["rupees_saved"]) + max(0, fert["rupees_saved"])

    return {
        "inputs": {
            "crop": crop, "crop_name": data["crops"][crop]["name"],
            "acres": acres, "area_ha": _round(acres * ACRE_TO_HA, 2),
            "soil": soil, "soil_name": data["soils"][soil]["name"],
            "stage": stage, "stage_name": data["stages"][stage]["name"],
            "place": place,
        },
        "weather_used": weather_used,
        "weather_note": None if weather_used else {
            "en": "Live weather was not available, so typical Tamil Nadu values were used (5 mm/day evaporation, no rain).",
            "ta": "நேரடி வானிலை கிடைக்கவில்லை; வழக்கமான தமிழ்நாட்டு மதிப்புகள் (நாளுக்கு 5 மி.மீ ஆவியாதல், மழை இல்லை) பயன்படுத்தப்பட்டன.",
        },
        "water": water,
        "fertilizer": fert,
        "soil_note": data["soils"][soil]["note"],
        "savings": {
            "water_litres_7_days": water["saved_litres"],
            "water_rupees_7_days": water["rupees_saved"],
            "fertilizer_rupees_season": max(0, fert["rupees_saved"]),
            "total_rupees": total,
            "assumptions": {
                "en": (f"Estimates. Water: pump of {int(settings.pump_flow_lph):,} L/hour costing "
                       f"₹{int(settings.pump_cost_per_hour)}/hour, compared with the usual fixed schedule. "
                       "Fertilizer: compared with the common habit of ~30% extra urea and ~10% extra DAP. "
                       "Prices are approximate; update them in the .env file."),
                "ta": (f"இவை மதிப்பீடுகள். நீர்: மணிக்கு {int(settings.pump_flow_lph):,} லிட்டர் பம்ப், மணிக்கு "
                       f"₹{int(settings.pump_cost_per_hour)} செலவு, வழக்கமான நிலையான அட்டவணையுடன் ஒப்பீடு. "
                       "உரம்: சுமார் 30% கூடுதல் யூரியா, 10% கூடுதல் டி.ஏ.பி இடும் பழக்கத்துடன் ஒப்பீடு. "
                       "விலைகள் தோராயமானவை."),
            },
        },
    }
