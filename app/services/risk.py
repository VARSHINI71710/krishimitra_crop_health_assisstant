"""Weather-based disease risk (fungal diseases and late blight).

Simple, explainable rules a farmer can understand:

Fungal risk (leaf spots, early blight, rusts, mildews) - points per day:
    +2  humidity >= 90% for 6 or more hours  (leaves stay wet)
    +1  average humidity >= 80%
    +1  rain >= 5 mm
    +1  average temperature 18-30 °C          (best range for most fungi)
    day level: 4-5 = High, 2-3 = Medium, 0-1 = Low

Late blight risk (tomato / potato), adapted from the Hutton criteria:
    a "blight day" has min temp >= 10 °C, average temp <= 25 °C
    and humidity >= 90% for 6 or more hours.
    2 blight days in a row = High, 1 blight day = Medium, none = Low.
"""
from __future__ import annotations

from typing import Any

LEVELS = ["Low", "Medium", "High"]
LEVEL_TA = {"Low": "குறைவு", "Medium": "நடுத்தரம்", "High": "அதிகம்"}


def _max_level(*levels: str) -> str:
    return max(levels, key=LEVELS.index)


def fungal_day_score(day: dict[str, Any]) -> int:
    score = 0
    if day["humid_hours"] >= 6:
        score += 2
    if day["rh_mean"] >= 80:
        score += 1
    if day["rain_mm"] >= 5:
        score += 1
    if 18 <= day["tmean"] <= 30:
        score += 1
    return score


def _day_level(score: int) -> str:
    return "High" if score >= 4 else "Medium" if score >= 2 else "Low"


def is_blight_day(day: dict[str, Any]) -> bool:
    return day["tmin"] >= 10 and day["tmean"] <= 25 and day["humid_hours"] >= 6


def _longest_run(flags: list[bool]) -> int:
    best = run = 0
    for f in flags:
        run = run + 1 if f else 0
        best = max(best, run)
    return best


def compute_risk(forecast: list[dict[str, Any]], crop: str | None = None) -> dict[str, Any]:
    if not forecast:
        raise ValueError("Forecast is empty")
    n = len(forecast)

    # ------------------------------------------------------------ fungal ----
    scores = [fungal_day_score(d) for d in forecast]
    day_levels = [_day_level(s) for s in scores]
    high_days = day_levels.count("High")
    med_days = day_levels.count("Medium")
    if high_days >= 2:
        fungal_level = "High"
    elif high_days == 1 or med_days >= 2:
        fungal_level = "Medium"
    else:
        fungal_level = "Low"

    wet_days = sum(1 for d in forecast if d["humid_hours"] >= 6)
    rainy = [d for d in forecast if d["rain_mm"] >= 1]
    total_rain = round(sum(d["rain_mm"] for d in forecast), 1)
    avg_t = round(sum(d["tmean"] for d in forecast) / n, 1)
    avg_rh = round(sum(d["rh_mean"] for d in forecast) / n, 1)

    f_en, f_ta = [], []
    if wet_days:
        f_en.append(f"{wet_days} of the next {n} days have humidity above 90% for 6+ hours, so leaves stay wet.")
        f_ta.append(f"அடுத்த {n} நாட்களில் {wet_days} நாட்கள் 6 மணி நேரத்திற்கு மேல் ஈரப்பதம் 90%-க்கு மேல் இருக்கும்; இலைகள் ஈரமாகவே இருக்கும்.")
    f_en.append(f"Average humidity will be {avg_rh}%.")
    f_ta.append(f"சராசரி ஈரப்பதம் {avg_rh}% ஆக இருக்கும்.")
    if rainy:
        f_en.append(f"About {total_rain} mm of rain is expected on {len(rainy)} day(s).")
        f_ta.append(f"{len(rainy)} நாட்களில் சுமார் {total_rain} மி.மீ மழை எதிர்பார்க்கப்படுகிறது.")
    else:
        f_en.append("No significant rain is expected.")
        f_ta.append("குறிப்பிடத்தக்க மழை எதிர்பார்க்கப்படவில்லை.")
    if 18 <= avg_t <= 30:
        f_en.append(f"Average temperature {avg_t}°C is in the range fungi like (18-30°C).")
        f_ta.append(f"சராசரி வெப்பநிலை {avg_t}°C பூஞ்சைகளுக்கு ஏற்ற அளவில் (18-30°C) உள்ளது.")
    else:
        f_en.append(f"Average temperature {avg_t}°C is outside the range fungi like best (18-30°C).")
        f_ta.append(f"சராசரி வெப்பநிலை {avg_t}°C பூஞ்சைகளுக்கு உகந்த அளவுக்கு (18-30°C) வெளியே உள்ளது.")

    # ------------------------------------------------------------ blight ----
    blight_flags = [is_blight_day(d) for d in forecast]
    blight_days = sum(blight_flags)
    run = _longest_run(blight_flags)
    blight_level = "High" if run >= 2 else "Medium" if blight_days == 1 else "Low"

    b_en, b_ta = [], []
    if blight_days:
        b_en.append(f"{blight_days} cool and wet day(s) (min ≥10°C, average ≤25°C, 6+ very humid hours) favour late blight.")
        b_ta.append(f"{blight_days} குளிர்ந்த ஈரமான நாட்கள் (குறைந்தபட்சம் ≥10°C, சராசரி ≤25°C, 6+ மணி நேர அதிக ஈரப்பதம்) பின் கருகல் நோய்க்குச் சாதகமானவை.")
        if run >= 2:
            b_en.append(f"{run} such days come in a row, which lets the disease spread fast.")
            b_ta.append(f"இதுபோன்ற {run} நாட்கள் தொடர்ச்சியாக வருவதால் நோய் வேகமாகப் பரவும்.")
    else:
        b_en.append("No cool, wet spells expected, so late blight is unlikely this week.")
        b_ta.append("குளிர்ந்த ஈரமான காலம் எதிர்பார்க்கப்படவில்லை; இந்த வாரம் பின் கருகல் நோய் வாய்ப்பு குறைவு.")
    if crop and crop.lower() not in {"tomato", "potato"}:
        b_en.append("Note: late blight mainly attacks tomato and potato.")
        b_ta.append("குறிப்பு: பின் கருகல் நோய் முக்கியமாகத் தக்காளி, உருளைக்கிழங்கைத் தாக்கும்.")

    overall = _max_level(fungal_level, blight_level)
    return {
        "overall": overall,
        "overall_ta": LEVEL_TA[overall],
        "fungal": {
            "level": fungal_level, "level_ta": LEVEL_TA[fungal_level],
            "reasons": {"en": f_en, "ta": f_ta},
        },
        "blight": {
            "level": blight_level, "level_ta": LEVEL_TA[blight_level],
            "reasons": {"en": b_en, "ta": b_ta},
        },
        "advice": ADVICE[overall],
        "days": [
            {"date": d["date"], "fungal_score": s, "fungal_level": lvl, "blight_day": b}
            for d, s, lvl, b in zip(forecast, scores, day_levels, blight_flags)
        ],
        "rules": {
            "en": "Fungal: points for 6+ very humid hours, humidity ≥80%, rain ≥5 mm and 18-30°C. "
                  "Late blight: cool (min ≥10°C, avg ≤25°C) days with 6+ hours of humidity ≥90%.",
            "ta": "பூஞ்சை: 6+ மணி நேர அதிக ஈரப்பதம், ஈரப்பதம் ≥80%, மழை ≥5 மி.மீ, 18-30°C ஆகியவற்றுக்குப் புள்ளிகள். "
                  "பின் கருகல்: 6+ மணி நேரம் ஈரப்பதம் ≥90% உள்ள குளிர்ந்த (குறைந்தபட்சம் ≥10°C, சராசரி ≤25°C) நாட்கள்.",
        },
    }


ADVICE: dict[str, dict[str, list[str]]] = {
    "High": {
        "en": ["Spray a protective fungicide (e.g. mancozeb 75 WP, 2.5 g per litre) before the wet days start.",
               "Remove and destroy any spotted leaves now.",
               "Do not irrigate in the evening; keep leaves dry.",
               "Scan your crop every 2 days with KrishiMitra."],
        "ta": ["ஈரமான நாட்கள் தொடங்கும் முன் பாதுகாப்புப் பூஞ்சைக்கொல்லி (எ.கா. மேன்கோசெப் 75 WP, 1 லிட்டருக்கு 2.5 கிராம்) தெளிக்கவும்.",
               "புள்ளிகள் உள்ள இலைகளை இப்போதே அகற்றி அழிக்கவும்.",
               "மாலையில் பாசனம் செய்ய வேண்டாம்; இலைகளை உலர்வாக வைக்கவும்.",
               "2 நாட்களுக்கு ஒருமுறை கிருஷிமித்ரா மூலம் பயிரை ஸ்கேன் செய்யவும்."],
    },
    "Medium": {
        "en": ["Check your crop every 2-3 days for new spots.",
               "Keep leaves dry: water at the base, in the morning.",
               "Keep a fungicide ready; spray if spots appear."],
        "ta": ["புதிய புள்ளிகள் உள்ளதா என 2-3 நாட்களுக்கு ஒருமுறை பயிரைச் சரிபார்க்கவும்.",
               "இலைகளை உலர்வாக வைக்கவும்: காலையில், செடியின் அடியில் பாசனம் செய்யவும்.",
               "பூஞ்சைக்கொல்லியைத் தயாராக வைக்கவும்; புள்ளிகள் தோன்றினால் தெளிக்கவும்."],
    },
    "Low": {
        "en": ["No spray is needed this week.", "Continue weekly leaf scanning."],
        "ta": ["இந்த வாரம் மருந்து தெளிக்கத் தேவையில்லை.", "வாரந்தோறும் இலை ஸ்கேன் செய்வதைத் தொடரவும்."],
    },
}
