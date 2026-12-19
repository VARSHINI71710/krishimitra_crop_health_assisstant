# Deploying KrishiMitra (free)

You need a **live prototype link** for Unstop. Two free options:

| | Hugging Face Spaces ⭐ recommended | Render (backup) |
|---|---|---|
| Real AI model | ✅ yes (16 GB RAM free CPU) | ❌ demo mode only (free plan has 512 MB RAM, too little for TensorFlow) |
| Weather, optimizer, dashboard | ✅ | ✅ |
| Sleeps when unused | after ~48 h without visits (wakes on next visit, ~1–2 min) | after 15 min (first visit then takes ~1 min) |
| Link looks like | `https://<user>-krishimitra.hf.space` | `https://krishimitra.onrender.com` |
| Saved scans/alerts | reset when the Space restarts | reset on every deploy/restart |

> Scan history is stored in SQLite inside the container, which free hosts wipe on restart.
> That is fine for a hackathon demo. For production, see "Future scope" in the README.

---

## Before you deploy: check it locally

```bash
pytest -q                                   # all tests pass
uvicorn app.main:app --reload               # http://localhost:8000 works
```

Optional, if you have Docker Desktop:

```bash
docker build -t krishimitra .
docker run -p 7860:7860 krishimitra         # open http://localhost:7860
```

Make sure your trained model is in `models/` (`krishimitra_mobilenetv2.keras` + `class_names.json`).
Without it the deployed app runs in demo mode (still works, but shows the demo banner).

---

## Option 1: Hugging Face Spaces (recommended)

### Step 1: Create the Space
1. Sign up at [huggingface.co](https://huggingface.co) (free).
2. Click your profile picture → **New Space**.
3. Fill in:
   * **Space name:** `krishimitra`
   * **License:** MIT
   * **SDK:** **Docker** → template **Blank**
   * **Hardware:** CPU basic (free)
   * **Visibility:** Public (judges must be able to open it)
4. Click **Create Space**.

The YAML block at the top of `README.md` already tells Hugging Face this is a Docker app on port 7860.
Keep it at the very top of the file.

### Step 2 (easiest): upload the files in the browser
1. In your new Space, open the **Files** tab → **Add file → Upload files**.
2. Drag in everything from your project folder **except** `.venv/`, `ml/dataset/`, `data/` and `.git/`.
   Make sure these are included: `Dockerfile`, `README.md`, `requirements.txt`, `app/`, `frontend/`, `models/`.
3. Write a commit message like "First deploy" → **Commit changes to main**.
   (The browser upload handles the large model file for you.)

### Step 2 (alternative): push with git
```bash
git lfs install                                   # one time; install git-lfs first if needed
git remote add space https://huggingface.co/spaces/<your-hf-username>/krishimitra
git push space main
```
When git asks for a password, paste a **Hugging Face access token** with *write* permission
(huggingface.co → Settings → Access Tokens → New token). Your normal password will not work.

If the push is rejected because of binary files, check that `git lfs install` was run **before** you
committed the model and images (`git lfs ls-files` should list `models/krishimitra_mobilenetv2.keras`).

### Step 3: Wait for the build
* Open the **App** tab. The first build takes about 5–10 minutes (TensorFlow is large).
* Click **Logs** to watch. Success looks like: `KrishiMitra started. Model mode: model`.
* Your link: `https://<your-hf-username>-krishimitra.hf.space`. Use this on Unstop.

### Step 4: Check it works
Open `https://<your-hf-username>-krishimitra.hf.space/api/health`. You should see `"status": "ok"`
and `"mode": "model"` (or `"demo"` if you did not upload a model).
Then scan a leaf, check the weather risk and make a plan on your phone.

### Updating later
Upload changed files again (or `git push space main`). The Space rebuilds automatically.

---

## Option 2: Render (free, used for the live demo)

Live link: **https://krishimitra-w2gy.onrender.com**

**Real AI model on Render:** the free plan cannot run full TensorFlow, so the app uses the small
TensorFlow Lite model instead. After training, upload `models/krishimitra_mobilenetv2.tflite` and
`models/class_names.json` (and optionally `metrics.json`) to GitHub (**Add file → Upload files**, into the
`models` folder). Render redeploys automatically; `/api/health` then shows `"mode": "model"` and
`"engine": "tflite"`.


1. Push your project to GitHub.
2. Sign up at [render.com](https://render.com) with your GitHub account.
3. **New → Blueprint** → pick your `krishimitra` repo → **Apply**.
   Render reads `render.yaml` and builds the lightweight image (no TensorFlow).
4. Wait ~5 minutes. Your link: `https://krishimitra.onrender.com` (or similar).
5. Test `https://<your-render-url>/api/health`.

Manual setup instead of Blueprint: **New → Web Service** → your repo → Runtime **Docker** →
Instance type **Free** → under *Environment* add `INSTALL_TF` = `false` → **Create Web Service**.
Set the Health Check Path to `/api/health` in Settings.

---

## Settings you can change on the host

Hugging Face: Space → **Settings → Variables and secrets**. Render: service → **Environment**.

| Variable | Example | Why |
|---|---|---|
| `DEFAULT_PLACE`, `DEFAULT_LAT`, `DEFAULT_LON` | `Madurai`, `9.9252`, `78.1198` | default weather location |
| `FORCE_DEMO_MODE` | `true` | show the demo even if a model is present |
| `PRICE_UREA_PER_KG`, `PRICE_DAP_PER_KG`, `PRICE_MOP_PER_KG` | `5.92` | update fertilizer prices |
| `PUMP_COST_PER_HOUR` | `60` | savings estimate |

No API keys are needed: Open-Meteo is free and keyless.

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| Space shows "Build error" | open Logs; most often a typo in `requirements.txt` or a missing file. Re-upload `Dockerfile` and `requirements.txt`. |
| Space builds but shows "Runtime error" / app does not open | check Logs for the Python error. Make sure `README.md` still starts with the `---` YAML block containing `app_port: 7860`. |
| `/api/health` says demo mode on Hugging Face | the model file was not uploaded, or is in the wrong folder. It must be `models/krishimitra_mobilenetv2.keras`. Check the log line `DEMO MODE: ...` for the reason. |
| Model fails to load ("could not be loaded") | the TensorFlow version differs from the one used for training. Pin it in `requirements.txt`, e.g. `tensorflow-cpu==2.19.*`. |
| Weather says "Could not reach the weather service" | Open-Meteo was briefly down; try again. The Plan screen still works with typical values. |
| Render: "Out of memory" | make sure `INSTALL_TF` is `false` on the free plan. |
| First visit is very slow | the free service was asleep. Open the link 2 minutes before your demo. |
