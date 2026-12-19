---
title: KrishiMitra
emoji: 🌱
colorFrom: green
colorTo: yellow
sdk: docker
app_port: 7860
pinned: false
license: mit
short_description: AI crop health assistant for small farmers in Tamil Nadu
---

# 🌱 KrishiMitra (கிருஷிமித்ரா): AI crop health assistant

**Smart Agriculture & Crop Management.** A mobile-friendly web app that helps small farmers in Tamil Nadu
**detect crop diseases from a leaf photo, get treatment advice in Tamil or English, receive weather-based
disease alerts, and plan water and fertilizer use**, with every scan and alert tracked on a farm dashboard.

📊 **Presentation:** [KrishiMitra_Presentation.pptx](docs/KrishiMitra_Presentation.pptx) ([download](https://github.com/VARSHINI71710/krishimitra_crop_health_assisstant/raw/main/docs/KrishiMitra_Presentation.pptx)) &nbsp;|&nbsp;
🧠 **Model training:** [`ml/README.md`](ml/README.md) &nbsp;|&nbsp;
🌐 **Live demo:** **[krishimitra-w2gy.onrender.com](https://krishimitra-w2gy.onrender.com)** (free server: the first visit may take ~1 minute to wake up)


> **Status of this submission:** every feature works on the live demo. **Disease detection runs in a clearly
> labelled demo mode**, because the AI model has not been trained yet. The training pipeline in `ml/` is complete
> and tested up to training, and a trained model plugs in without code changes (upload two files to `models/`).

---

## 📌 The problem

* Most farmers in Tamil Nadu farm less than 2 hectares and rarely have quick access to a plant doctor.
  By the time a disease is identified, it has often spread across the field.
* Diseases such as **late blight** can destroy a tomato or potato crop within days in cool, wet weather,
  yet farmers get no warning before that weather arrives.
* Water and fertilizer are often applied on a **fixed habit** (irrigating even after rain, extra urea),
  which wastes money, groundwater and soil health.
* Most agri apps are in English, with small buttons and complex screens.

## 💡 Our solution

KrishiMitra puts four simple tools in one app that works on any phone browser, with no installation:

| | Feature | What the farmer gets |
|---|---|---|
| 📷 | **Crop disease detection** | Take a leaf photo → crop, disease (or healthy), confidence score and top-3 possibilities from a MobileNetV2 deep-learning model |
| 🌿 | **Treatment advice** | Causes, symptoms, **organic** and chemical treatment, and prevention, in **Tamil and English** |
| 🌦️ | **Weather disease alert** | 7-day forecast (Open-Meteo) → **Low / Medium / High** risk for fungal disease and late blight, with the reasons explained |
| 💧 | **Resource optimizer** | 7-day irrigation schedule, NPK fertilizer plan in kg and bags, best day to apply, and **estimated ₹ savings** |
| 🏡 | **Farm dashboard** | Scan history, crop health trend chart, active alerts |
| 🔊 | **Voice readout** | Results read aloud in **Tamil or English**, for farmers who find reading hard |
| 📤 | **Share & report** | Share a result on **WhatsApp** in one tap, or **print / save as PDF** to show the agriculture officer |
| 📲 | **Install as an app** | Add to the phone's home screen; opens and shows saved data even **offline** |

Designed for farmers: **light theme, big buttons, simple words, one-tap Tamil ↔ English**, works on low-end phones.

**Two layouts, one tap apart:** 📱 **Mobile view** (bottom tab bar, one column) and 🖥️ **Website view** (side menu,
form and result side by side). The app picks the right one for the screen automatically, and the farmer or a judge
can switch at any time with the 📱 / 🖥️ buttons in the header. The choice is remembered.

## 📸 Screenshots

| Scan result | Weather risk | Water & fertilizer plan | Farm dashboard |
|---|---|---|---|
| ![Scan result](docs/screenshots/result.jpg) | ![Weather risk](docs/screenshots/weather.jpg) | ![Plan](docs/screenshots/plan.jpg) | ![Dashboard](docs/screenshots/farm.jpg) |

**🖥️ Website view** (same app on a laptop: side menu, form and result side by side)

| Weather risk | Farm dashboard |
|---|---|
| ![Website view: weather](docs/screenshots/website-weather.jpg) | ![Website view: dashboard](docs/screenshots/website-farm.jpg) |

> Screenshots show demo mode (no trained model yet). After training, replace them with screenshots from your phone
> (save them in `docs/screenshots/` with the same file names).

## 📊 Presentation

7-slide pitch deck (PowerPoint, with speaker notes): **[docs/KrishiMitra_Presentation.pptx](docs/KrishiMitra_Presentation.pptx)** · [⬇️ download](https://github.com/VARSHINI71710/krishimitra_crop_health_assisstant/raw/main/docs/KrishiMitra_Presentation.pptx)

| # | Slide | Content |
|---|---|---|
| 1 | Problem | Up to 40% of crops lost to pests and diseases (FAO); 92% of Tamil Nadu farm holdings are small or marginal |
| 2 | Solution | Snap → Diagnose → Treat → Prevent & save |
| 3 | Architecture | Flowchart: web app, FastAPI, disease AI, risk engine, optimizer, Open-Meteo, training pipeline |
| 4 | Features & demo | Screenshots of the five core screens, plus voice readout, WhatsApp share, PDF report, offline app and two views |
| 5 | Tech stack | Frontend, backend, AI/ML, data, external API, DevOps |
| 6 | Impact | Result in under 3 seconds, up to 36% less irrigation water (simulated), 7-day early warning; model status stated honestly |
| 7 | Future scope | Field-photo fine-tuning, offline Android app, Tamil voice, WhatsApp alerts, IoT |

## 🏗️ Architecture

```mermaid
flowchart LR
    F["👩‍🌾 Farmer<br/>phone browser"] -->|HTTPS| UI["Web app<br/>HTML + Tailwind + JS<br/>Tamil / English"]
    UI -->|REST /api| API["FastAPI backend<br/>Python"]

    subgraph Backend["KrishiMitra server (Docker)"]
        API --> CLS["Disease classifier<br/>MobileNetV2<br/>TensorFlow / Keras"]
        API --> KB["Treatment knowledge base<br/>19 classes, EN + TA (JSON)"]
        API --> RISK["Disease risk engine<br/>humidity, rain, temperature rules"]
        API --> OPT["Resource optimizer<br/>FAO-56 water balance + NPK plan"]
        API --> DB[("SQLite<br/>scans, alerts, plans")]
    end

    RISK --> WX["☁️ Open-Meteo API<br/>7-day forecast (free, no key)"]
    OPT --> WX
    TRAIN["ml/train.py<br/>PlantVillage dataset"] -.->|trained model .keras| CLS
```

**How a scan works:**

```mermaid
sequenceDiagram
    actor Farmer
    participant App as Web app
    participant API as FastAPI
    participant Model as MobileNetV2
    participant DB as SQLite
    Farmer->>App: Take leaf photo (+ optional crop)
    App->>API: POST /api/predict (image)
    API->>API: Validate image (type, size, rotation)
    API->>Model: 224x224 RGB pixels
    Model-->>API: Probabilities for 19 classes
    API->>API: Top-3, confidence check, add EN/TA treatment
    API->>DB: Save scan, create alert if diseased
    API-->>App: Result + treatment advice
    App-->>Farmer: Disease, confidence, what to do
```

## ⚙️ How it works

**1. Disease detection.** MobileNetV2 pre-trained on ImageNet, fine-tuned on the PlantVillage dataset for the
19 classes most relevant to Tamil Nadu: **tomato (10), maize (4), potato (3), capsicum/chilli (2)**.
Preprocessing is inside the model, photos are auto-rotated, and results below 55% confidence ask the farmer
to retake the photo. If no trained model is present, the app runs in a clearly labelled **demo mode**.
Training details and accuracy: [`ml/README.md`](ml/README.md).

**2. Weather disease risk** (explainable rules, see `app/services/risk.py`):
* *Fungal risk:* points per day for 6+ hours of humidity ≥ 90% (leaf wetness), average humidity ≥ 80%,
  rain ≥ 5 mm, temperature 18–30 °C.
* *Late blight risk* (adapted Hutton criteria): cool days (min ≥ 10 °C, mean ≤ 25 °C) with 6+ very humid
  hours; two in a row = High.

**3. Resource optimizer** (see `app/services/optimizer.py`):
* *Water:* daily soil water balance, crop water use = Kc (FAO-56, by crop and stage) × ET₀ (from the forecast),
  minus effective rain; irrigate when the soil's readily available water is used up, and **wait if good rain
  is forecast tomorrow**. Paddy uses alternate wetting and drying.
* *Fertilizer:* Tamil Nadu blanket NPK recommendation split by stage → urea, DAP, MOP in kg and bags,
  adjusted for soil (e.g. less potash on black soil), applied on a day without heavy rain.
* *Savings:* compared with a typical fixed irrigation habit and ~30% extra urea; all assumptions are shown
  in the app and can be changed in `.env`.

## 🧰 Tech stack

| Layer | Technology |
|---|---|
| Frontend | HTML5, Tailwind CSS v4 (pre-built), vanilla JavaScript, SVG chart, Web Speech API, Web Share API, PWA (service worker) |
| Backend | Python 3.11, FastAPI, Uvicorn, Pydantic |
| AI / ML | TensorFlow / Keras, MobileNetV2 transfer learning, NumPy, Pillow |
| Data | SQLite, JSON knowledge base (English + Tamil) |
| External API | Open-Meteo forecast + geocoding (free, no API key) |
| DevOps | Docker, Hugging Face Spaces, Render, pytest |

## 📁 Project structure

```
krishimitra_crop_health_assisstant/
├── app/                      # FastAPI backend
│   ├── main.py               # app, error handling, serves the frontend
│   ├── config.py             # settings from .env
│   ├── database.py           # SQLite (scans, alerts, plans)
│   ├── schemas.py            # input validation
│   ├── routers/              # predict, weather, optimizer, dashboard, meta
│   ├── services/             # classifier, knowledge, weather, risk, optimizer, alerts
│   └── data/                 # diseases.json (EN+TA), crops.json, locations.json, class_names.json
├── frontend/                 # index.html, css/, js/ (app.js, features.js), manifest.json, sw.js, icons/
├── ml/                       # train.py, download_dataset.py, Colab notebook, training guide
├── models/                   # trained model goes here
├── tests/                    # pytest suite
├── docs/                     # KrishiMitra_Presentation.pptx, DEPLOYMENT.md, screenshots, diagrams
├── Dockerfile, render.yaml, requirements.txt, .env.example
```

## 🚀 Setup and run (3 commands)

Requirements: **Python 3.10–3.12** (3.11 recommended) and git.

Get the code:

```bash
git clone https://github.com/VARSHINI71710/krishimitra_crop_health_assisstant.git
cd krishimitra_crop_health_assisstant
```

Then run:

```bash
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```

Open **http://localhost:8000** (farmer app) or **http://localhost:8000/docs** (interactive API docs).

<details>
<summary>Using a virtual environment (recommended)</summary>

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate      macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # Windows: copy .env.example .env
uvicorn app.main:app --reload
```
</details>

### Train the AI model
Without a model the app works in demo mode. To train (free GPU on Google Colab, ~30–45 min):
open `ml/KrishiMitra_Train_Colab.ipynb` in Colab, or locally:

```bash
pip install -r ml/requirements-train.txt
python ml/download_dataset.py
python ml/train.py
```

Full guide: [`ml/README.md`](ml/README.md).

## ✅ Testing

```bash
pip install -r requirements-dev.txt
pytest -q
```

**33 automated tests** cover image validation, the classifier (demo mode), the bilingual knowledge base, weather parsing,
risk rules, the optimizer, the database, dataset handling and all API endpoints (weather is mocked, so no
internet is needed).

**Manual test checklist**

| Feature | Steps | Expected |
|---|---|---|
| Disease detection | Scan → Tomato → choose a leaf photo → Check this leaf | Disease, confidence, top-3 possibilities, treatment |
| Validation | Upload a .txt file / a 20 px image | Clear error message, no crash |
| Tamil | Tap **தமிழ்** on any screen | All labels and advice switch to Tamil |
| Weather risk | Weather → Ooty (Nilgiris) → Potato → Check risk | Overall risk, reasons, 7-day forecast |
| Optimizer | Plan → Tomato, 2 acres, Red soil, Flowering → Make my plan | Savings, 7-day schedule, fertilizer in kg/bags |
| Dashboard | My farm | Scan count, trend chart, alerts (dismiss works), history (delete works) |
| Layouts | Tap 📱 **Mobile** and 🖥️ **Website** in the header (try on a laptop and a phone) | Bottom tab bar vs side menu with side-by-side panels; choice kept after reload |
| Voice | On any result tap 🔊 **Listen** (in English, then in தமிழ்) | Result read aloud; tap ⏹️ **Stop** to end |
| Share / PDF | Tap 📤 **Share**, then 🖨️ **Print / PDF** → "Save as PDF" | WhatsApp / share sheet opens; clean one-page report |
| Install & offline | Phone Chrome: tap 📲 **Install** (iPhone: Share → Add to Home Screen); then turn off internet and open it | App icon on home screen; opens offline with a blue "offline" banner |
| Offline weather | Disconnect internet → Check risk | Friendly error; Plan still works with typical values |

## 🔌 API endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/health` | status + model mode (model/demo) + test accuracy |
| GET | `/api/options` | crops, soils, stages, districts for the forms |
| POST | `/api/predict` | leaf photo (`file`, optional `crop_hint`, `place`) → diagnosis + treatment |
| GET | `/api/diseases`, `/api/diseases/{class}` | disease list / full advice |
| GET | `/api/weather/risk?lat=&lon=&place=&crop=` | 7-day forecast + fungal/blight risk |
| GET | `/api/geocode?q=` | search a village or town |
| GET | `/api/locations` | 20 Tamil Nadu district presets |
| POST | `/api/optimize` | `{crop, acres, soil, stage, lat, lon}` → water + fertilizer plan |
| GET | `/api/dashboard` | stats, trend, recent scans, alerts, plans |
| DELETE | `/api/scans/{id}` · POST `/api/alerts/{id}/dismiss` | manage history and alerts |

## ☁️ Deployment

Step-by-step guide: **[`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md)**.

* **Hugging Face Spaces:** Docker Spaces now need a paid Hugging Face plan. With one, create a Docker Space and
  upload the project; this README's YAML header already configures it (port 7860).
* **Render (free, live demo):** New → Blueprint → select this repo (`render.yaml`). Runs the real model with the
  small TensorFlow Lite runtime once `models/krishimitra_mobilenetv2.tflite` is uploaded.
* **Any Docker host:** `docker build -t krishimitra . && docker run -p 7860:7860 krishimitra`.

## ⚠️ Accuracy and limitations

* **The disease model is not trained yet in this submission**, so disease results are simulated and labelled
  "demo mode". MobileNetV2 transfer learning on PlantVillage typically reaches about 96–99% on held-out
  PlantVillage images in published work; we will report our own number after training. Accuracy on real field
  photos is lower, because PlantVillage images have plain backgrounds and good light. The app reduces that risk
  with crop selection, a low-confidence "retake photo" message and top-3 predictions. See `ml/README.md`.
* Treatment doses are general guidance. The app always shows a safety note and advises confirming with the
  local Krishi Vigyan Kendra (KVK) or agriculture officer.
* Savings are estimates with clearly stated assumptions; fertilizer prices change and can be updated in `.env`.
* Free hosting resets the SQLite database on restart.

## 🔭 Future scope

1. **Fine-tune on Tamil Nadu field photos** collected with farmers and KVKs (much better real-world accuracy).
2. **More crops:** paddy (blast, brown spot), banana, groundnut, coconut, sugarcane.
3. **Offline Android app** using the exported TensorFlow Lite model (`--tflite`), for areas without network.
4. **Tamil voice:** read results aloud and accept voice questions for farmers who cannot read easily.
5. **WhatsApp / SMS alerts** for High weather risk, even on feature phones.
6. **Soil Health Card integration** for field-specific fertilizer doses; IoT soil-moisture sensors for irrigation.
7. **Farmer accounts and multiple fields**, with PostgreSQL storage, and a district-level disease outbreak map
   for agriculture officers.
8. **Market prices** (eNAM / Agmarknet) and links to government schemes (PM-KISAN, PMFBY crop insurance).

## 🙏 Credits

* **PlantVillage dataset:** Hughes & Salathé, and Mohanty, Hughes & Salathé (2016), *Using Deep Learning for
  Image-Based Plant Disease Detection*. [github.com/spMohanty/PlantVillage-Dataset](https://github.com/spMohanty/PlantVillage-Dataset)
* **Weather data:** [Open-Meteo](https://open-meteo.com) (CC BY 4.0)
* **Crop coefficients:** FAO Irrigation and Drainage Paper 56. Fertilizer recommendations based on TNAU Agritech guidance.

## 📄 License

MIT. See [LICENSE](LICENSE). Advice in this app does not replace an agricultural expert.
