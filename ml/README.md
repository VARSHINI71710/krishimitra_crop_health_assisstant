# Training the KrishiMitra disease model

The app runs without a model (demo mode). Training one takes **one command after the download**,
and the app picks it up automatically from `models/`.

| What | Value |
|---|---|
| Model | MobileNetV2 (ImageNet weights) + new classifier head, fine-tuned |
| Input | 224 × 224 RGB leaf photo (preprocessing is built into the model) |
| Classes | 19 (tomato 10, maize 4, potato 3, capsicum 2) — see `app/data/class_names.json` |
| Data | PlantVillage colour images, about 26,600 images for these 19 classes |
| Split | 80% train / 10% validation / 10% test, stratified per class, fixed seed |
| Model size | about 10 MB (`.keras`), about 3 MB (`.tflite`) |

## Option A: Google Colab (recommended, free GPU, ~30–45 min)

1. Push the project to GitHub (see the main README).
2. Open [colab.research.google.com](https://colab.research.google.com) → **File → Upload notebook** → choose `ml/KrishiMitra_Train_Colab.ipynb`.
3. **Runtime → Change runtime type → T4 GPU**.
4. **Runtime → Run all** (the notebook already clones your repository).
5. The last cell downloads `krishimitra_model.zip`. Unzip it into your project's `models/` folder.
6. On your laptop, install the **same TensorFlow version** that Colab printed (e.g. `pip install "tensorflow==2.19.*"`), then restart the app.

## Option B: your own computer

```bash
pip install -r ml/requirements-train.txt
python ml/download_dataset.py          # ~600-800 MB, 5-20 minutes, no account needed
python ml/train.py                      # GPU: ~20-30 min | CPU only: several hours
```

Just want to check the pipeline works first (5–10 minutes on a CPU, accuracy will be low)?

```bash
python ml/train.py --quick
```

### Dataset download options

| Command | Source | Account? | Size |
|---|---|---|---|
| `python ml/download_dataset.py` | Official GitHub repo `spMohanty/PlantVillage-Dataset` (only our 19 folders) | No | ~600–800 MB |
| `python ml/download_dataset.py --source kaggle` | Kaggle `abdallahalidev/plantvillage-dataset` | Yes (API token in `~/.kaggle/kaggle.json`) | ~2 GB |
| Already have PlantVillage? | `python ml/train.py --data-dir path/to/folder` | — | — |

`train.py` searches the folder for the class sub-folders and understands the different spellings used by
different copies (e.g. `Corn_(maize)___Common_rust_` and `Corn___Common_rust`). Grayscale and segmented
copies are skipped automatically.

### Useful options

| Option | Default | Meaning |
|---|---|---|
| `--epochs` | 6 | phase 1: train only the new head |
| `--fine-tune-epochs` | 6 | phase 2: also train the top MobileNetV2 layers |
| `--fine-tune-layers` | 40 | how many top layers to unfreeze |
| `--batch-size` | 32 | lower it (16) if you run out of memory |
| `--limit-per-class` | all | use fewer images for faster experiments |
| `--no-tflite` | export on | skip the TensorFlow Lite model (Render needs it, so keep it on) |

## What you get in `models/`

| File | Used by |
|---|---|
| `krishimitra_mobilenetv2.keras` | the app on a laptop with full TensorFlow |
| `krishimitra_mobilenetv2.tflite` | **the live app on Render** (small TensorFlow Lite runtime). Upload this + `class_names.json` to GitHub's `models/` folder |
| `class_names.json` | the app (class order) |
| `metrics.json` | the app shows the test accuracy in `/api/health`; use the numbers in your slides |
| `training_curves.png`, `confusion_matrix.png` | slides / README |
| `training_log_phase1.csv`, `training_log_phase2.csv`, `training_history.json` | your report |

After training, restart the app and open http://localhost:8000/api/health. It should show `"mode": "model"`.

## Expected accuracy (be honest about this with the judges)

| Situation | Expected |
|---|---|
| Held-out PlantVillage test images (lab photos) | **about 96–99%** accuracy, top-3 above 99% |
| `--quick` mode | 60–85% (pipeline check only, do not report it) |
| Real photos taken in a farmer's field | **much lower**, often 30–60% |

Why the field number is lower:

* PlantVillage photos were taken in a lab: one leaf, plain background, good light. Field photos have
  several leaves, soil, shadows and blur. The original PlantVillage authors (Mohanty et al., 2016) got about
  99% on their own held-out images but about 31% on leaf photos collected from the internet.
* The dataset contains several photos of the same leaf, so a random split can put near-duplicates in both
  train and test, which makes the test score a little optimistic. (The Hugging Face copy
  `mohanty/PlantVillage` has leaf-grouped splits if you want a stricter test.)

How KrishiMitra handles this in the app:

* strong augmentation during training (rotation, zoom, brightness, contrast);
* the farmer can pick the crop first, which removes confusion with other crops;
* low-confidence results (below 55%) show a "retake the photo" message instead of a confident answer;
* the top-3 predictions are always shown.

Classes that are usually weakest: maize grey leaf spot vs northern leaf blight, tomato early blight vs
target spot, and potato healthy (only 152 images; class weights are used to compensate).

**Suggested line for your slides:** "98% accuracy on the PlantVillage test set (19 classes). Field accuracy is
lower; we handle it with crop selection, confidence checks and a roadmap to fine-tune on Tamil Nadu field photos."
Replace 98% with the number from your own `metrics.json`.

## Troubleshooting

| Problem | Fix |
|---|---|
| `No PlantVillage class folders found` | run `python ml/download_dataset.py`, or pass `--data-dir` pointing at the folder that contains `Tomato___healthy` etc. |
| `These classes are missing` | the download was interrupted. Run `download_dataset.py` again; it resumes. |
| Out of memory | `--batch-size 16` |
| App still says demo mode | the files must be `models/krishimitra_mobilenetv2.keras` and `models/class_names.json`; check the server log for the exact reason |
| Model fails to load on laptop | install the same TensorFlow version as the one used for training |
