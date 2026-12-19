"""Crop disease classifier.

* REAL mode: loads the MobileNetV2 model trained by ml/train.py (Keras .keras file).
  The model already contains its own preprocessing layer, so we feed raw RGB
  pixels (0-255) resized to IMG_SIZE x IMG_SIZE.
* DEMO mode: used automatically when the model file or TensorFlow is missing
  (or FORCE_DEMO_MODE=true). It uses simple colour statistics so the whole app
  can be demonstrated end to end. Every demo result is clearly labelled and
  must NOT be used as a real diagnosis.
"""
from __future__ import annotations

import hashlib
import io
import json
import logging
import threading
from dataclasses import dataclass
from typing import Any

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from app.config import settings
from app.services import knowledge

log = logging.getLogger("krishimitra.classifier")

MIN_SIDE_PX = 64          # smaller images carry too little detail
MAX_PIXELS = 40_000_000   # protects the server from "decompression bomb" images


class ImageValidationError(ValueError):
    """Raised when the uploaded file is not a usable photo."""


@dataclass
class LoadedImage:
    image: Image.Image          # RGB, EXIF-rotated
    leaf_fraction: float        # share of pixels that look like plant tissue


# --------------------------------------------------------------- helpers ----
def load_image(data: bytes) -> LoadedImage:
    """Decode and validate an uploaded image. Raises ImageValidationError."""
    if not data:
        raise ImageValidationError("The file is empty. Please choose a photo.")
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    try:
        img = Image.open(io.BytesIO(data))
        img.verify()                         # detects truncated / fake files
        img = Image.open(io.BytesIO(data))   # verify() closes the file, so reopen
        img = ImageOps.exif_transpose(img)   # phone photos are often rotated
        img = img.convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ImageValidationError(
            "This file is not a valid image. Please upload a JPG or PNG photo of a leaf."
        ) from exc

    if min(img.size) < MIN_SIDE_PX:
        raise ImageValidationError(
            f"The photo is too small ({img.size[0]}x{img.size[1]} px). "
            f"Please use a photo at least {MIN_SIDE_PX}x{MIN_SIDE_PX} px."
        )
    return LoadedImage(image=img, leaf_fraction=_plant_pixel_fraction(img))


def _hsv_small(img: Image.Image) -> np.ndarray:
    small = img.copy()
    small.thumbnail((128, 128))
    return np.asarray(small.convert("HSV"), dtype=np.float32)


def _plant_pixel_fraction(img: Image.Image) -> float:
    """Rough share of pixels that are green/yellow/brown plant colours."""
    hsv = _hsv_small(img)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    # PIL hue is 0-255. Plant colours (brown -> yellow -> green) span ~10-130.
    plant = (h >= 10) & (h <= 130) & (s >= 40) & (v >= 40)
    return float(plant.mean())


def _lesion_fraction(img: Image.Image) -> float:
    """Share of plant pixels that are yellow/brown (possible disease spots)."""
    hsv = _hsv_small(img)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    plant = (h >= 10) & (h <= 130) & (s >= 40) & (v >= 40)
    lesion = plant & (h < 40)                       # brown / yellow hues
    dark = plant & (v < 90)                          # dark necrotic patches
    n = max(int(plant.sum()), 1)
    return float((lesion | dark).sum() / n)


def thumbnail_jpeg(img: Image.Image, size: int = 320) -> bytes:
    """Small JPEG kept for the scan history (saves disk space)."""
    thumb = img.copy()
    thumb.thumbnail((size, size))
    buf = io.BytesIO()
    thumb.save(buf, format="JPEG", quality=80)
    return buf.getvalue()


# ------------------------------------------------------------ classifier ----
class DiseaseClassifier:
    def __init__(self) -> None:
        self.model: Any = None
        self.class_names: list[str] = knowledge.default_class_names()
        self.demo_mode: bool = True
        self.reason: str = "not loaded yet"
        self.img_size: int = settings.img_size
        self.test_accuracy: float | None = None
        self.engine: str | None = None          # "keras", "tflite" or None (demo)
        self._lock = threading.Lock()

    # .................................................................. load
    def load(self) -> None:
        """Load the trained model, or fall back to demo mode.

        Two model formats are supported:
          1. Keras (.keras) with full TensorFlow: used on a laptop or a big server.
          2. TensorFlow Lite (.tflite) with the small LiteRT runtime: fits in a
             512 MB free server (e.g. Render). Exported by ml/train.py.
        The first one that loads is used.
        """
        self.engine = None
        if settings.force_demo_mode:
            self._use_demo("FORCE_DEMO_MODE is true")
            return
        keras_file, tflite_file = settings.model_path, settings.tflite_model_path
        if not keras_file.exists() and not tflite_file.exists():
            self._use_demo(f"no model file found ({keras_file.name} or {tflite_file.name}); "
                           "train it with ml/train.py")
            return

        problems = []
        if keras_file.exists():
            try:
                self._load_keras(keras_file)
            except ImportError:
                problems.append("TensorFlow is not installed (needed for the .keras file)")
            except Exception as exc:  # corrupt file, version mismatch, ...
                log.exception("Could not load Keras model")
                problems.append(f"{keras_file.name} could not be loaded: {exc}")
        if self.engine is None and tflite_file.exists():
            try:
                self._load_tflite(tflite_file)
            except ImportError:
                problems.append("no TensorFlow Lite runtime installed (pip install ai-edge-litert)")
            except Exception as exc:
                log.exception("Could not load TFLite model")
                problems.append(f"{tflite_file.name} could not be loaded: {exc}")
        if self.engine is None:
            self._use_demo("; ".join(problems))
            return

        metrics_file = settings.model_path.parent / "metrics.json"
        if metrics_file.exists():
            try:
                self.test_accuracy = json.loads(metrics_file.read_text(encoding="utf-8")).get("test_accuracy")
            except (ValueError, OSError):
                self.test_accuracy = None
        self.demo_mode = False
        log.info("Disease model ready: %s", self.reason)

    def _read_class_names(self, n_out: int) -> None:
        if settings.class_names_path.exists():
            with settings.class_names_path.open(encoding="utf-8") as f:
                self.class_names = json.load(f)
        if n_out != len(self.class_names):
            raise ValueError(f"model has {n_out} outputs but {len(self.class_names)} class names")

    def _load_keras(self, path) -> None:
        import tensorflow as tf  # imported lazily: heavy, and optional
        model = tf.keras.models.load_model(path, compile=False)
        n_out = int(model.output_shape[-1])
        self._read_class_names(n_out)
        if model.input_shape[1]:          # use the size the model was trained with
            self.img_size = int(model.input_shape[1])
        model(np.zeros((1, self.img_size, self.img_size, 3), np.float32), training=False)  # warm-up
        self.model, self.engine = model, "keras"
        self.reason = f"loaded {path.name} with TensorFlow ({n_out} classes)"

    def _load_tflite(self, path) -> None:
        interpreter_cls = None
        for module in ("ai_edge_litert.interpreter", "tflite_runtime.interpreter"):
            try:
                interpreter_cls = __import__(module, fromlist=["Interpreter"]).Interpreter
                break
            except ImportError:
                continue
        if interpreter_cls is None:
            import tensorflow as tf  # raises ImportError if not installed either
            interpreter_cls = tf.lite.Interpreter
        interp = interpreter_cls(model_path=str(path))
        interp.allocate_tensors()
        inp = interp.get_input_details()[0]
        out = interp.get_output_details()[0]
        n_out = int(out["shape"][-1])
        self._read_class_names(n_out)
        self.img_size = int(inp["shape"][1])
        self.model, self.engine = interp, "tflite"
        self._tfl_in, self._tfl_out = inp["index"], out["index"]
        self._tfl_dtype = inp["dtype"]
        self._tflite_run(np.zeros((1, self.img_size, self.img_size, 3), np.float32))  # warm-up
        self.reason = f"loaded {path.name} with TensorFlow Lite ({n_out} classes)"

    def _tflite_run(self, batch: np.ndarray) -> np.ndarray:
        self.model.set_tensor(self._tfl_in, batch.astype(self._tfl_dtype))
        self.model.invoke()
        return np.array(self.model.get_tensor(self._tfl_out))

    def _use_demo(self, reason: str) -> None:
        self.model = None
        self.engine = None
        self.class_names = knowledge.default_class_names()
        self.demo_mode = True
        self.reason = reason
        log.warning("DEMO MODE: %s", reason)

    # ............................................................... predict
    def predict(self, loaded: LoadedImage, crop_hint: str | None = None) -> dict[str, Any]:
        if self.demo_mode:
            probs = self._demo_probs(loaded.image, crop_hint)
        else:
            probs = self._model_probs(loaded.image)
        probs = self._apply_crop_hint(probs, crop_hint)

        order = np.argsort(probs)[::-1]
        top3 = []
        for idx in order[:3]:
            name = self.class_names[int(idx)]
            crop, disease = knowledge.parse_class_name(name)
            top3.append({"class_name": name, "crop": crop, "disease": disease,
                         "confidence": round(float(probs[idx]), 4)})
        best = top3[0]
        return {
            "class_name": best["class_name"],
            "confidence": best["confidence"],
            "top3": top3,
            "is_healthy": "healthy" in best["class_name"].lower(),
            "demo_mode": self.demo_mode,
            "low_confidence": best["confidence"] < settings.low_confidence_threshold,
        }

    def _model_probs(self, img: Image.Image) -> np.ndarray:
        size = self.img_size
        arr = np.asarray(img.resize((size, size), Image.BILINEAR), dtype=np.float32)
        with self._lock:  # models are not guaranteed thread-safe
            if self.engine == "tflite":
                out = self._tflite_run(arr[np.newaxis, ...])
            else:
                out = self.model(arr[np.newaxis, ...], training=False)
        probs = np.asarray(out)[0].astype(np.float64)
        # Safety: if the model outputs logits instead of softmax, normalise them
        if probs.min() < 0 or not np.isclose(probs.sum(), 1.0, atol=1e-3):
            e = np.exp(probs - probs.max())
            probs = e / e.sum()
        return probs

    def _demo_probs(self, img: Image.Image, crop_hint: str | None) -> np.ndarray:
        """Deterministic fake prediction: same photo -> same answer."""
        digest = int(hashlib.sha256(img.tobytes()[:200_000]).hexdigest(), 16)
        prefixes = sorted({c.split("___", 1)[0] for c in self.class_names})
        crop = crop_hint if crop_hint in prefixes else prefixes[digest % len(prefixes)]
        crop_classes = [i for i, c in enumerate(self.class_names) if c.startswith(crop + "___")]
        healthy = [i for i in crop_classes if "healthy" in self.class_names[i].lower()]
        diseased = [i for i in crop_classes if i not in healthy]

        if _lesion_fraction(img) < 0.03 and healthy:
            winner = healthy[0]
        else:
            winner = diseased[(digest >> 8) % len(diseased)] if diseased else crop_classes[0]

        probs = np.full(len(self.class_names), 0.002)
        confidence = 0.62 + ((digest >> 16) % 30) / 100            # 0.62 - 0.91
        probs[winner] = confidence
        others = [i for i in crop_classes if i != winner]
        rest = 1.0 - confidence - 0.002 * (len(self.class_names) - len(crop_classes))
        for rank, i in enumerate(others):
            probs[i] = rest * (0.6 if rank == 0 else 0.4 / max(len(others) - 1, 1))
        return probs / probs.sum()

    def _apply_crop_hint(self, probs: np.ndarray, crop_hint: str | None) -> np.ndarray:
        """If the farmer told us the crop, only keep classes of that crop."""
        if not crop_hint:
            return probs
        mask = np.array([c.startswith(crop_hint + "___") for c in self.class_names])
        if not mask.any() or probs[mask].sum() <= 0:
            return probs  # unknown hint: ignore it
        masked = np.where(mask, probs, 0.0)
        return masked / masked.sum()

    def status(self) -> dict[str, Any]:
        return {
            "mode": "demo" if self.demo_mode else "model",
            "demo_mode": self.demo_mode,
            "reason": self.reason,
            "num_classes": len(self.class_names),
            "engine": self.engine,
            "model_file": (settings.tflite_model_path.name if self.engine == "tflite"
                           else settings.model_path.name),
            "test_accuracy": self.test_accuracy,
        }


# Single shared instance used by the API
classifier = DiseaseClassifier()
