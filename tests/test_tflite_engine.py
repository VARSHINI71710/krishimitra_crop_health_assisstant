"""The TensorFlow Lite path of the classifier (used on Render's free plan).

A fake LiteRT interpreter stands in for the real one, so this test runs without
TensorFlow and without a trained model.
"""
import json
import sys
import types

import numpy as np

from app.config import settings
from app.services import classifier as clf_module
from app.services.classifier import DiseaseClassifier, load_image
from tests.conftest import make_leaf_jpeg

CLASSES = json.loads((settings.data_dir / "class_names.json").read_text(encoding="utf-8"))
TARGET = CLASSES.index("Tomato___Late_blight")


class FakeInterpreter:
    """Mimics ai_edge_litert.interpreter.Interpreter for a 224x224 -> 19 class model."""
    def __init__(self, model_path):
        assert model_path.endswith(".tflite")
        self.inputs = None

    def allocate_tensors(self):
        pass

    def get_input_details(self):
        return [{"index": 0, "shape": np.array([1, 224, 224, 3]), "dtype": np.float32}]

    def get_output_details(self):
        return [{"index": 1, "shape": np.array([1, len(CLASSES)]), "dtype": np.float32}]

    def set_tensor(self, index, value):
        assert value.shape == (1, 224, 224, 3) and value.dtype == np.float32
        self.inputs = value

    def invoke(self):
        pass

    def get_tensor(self, index):
        out = np.full((1, len(CLASSES)), 0.01, dtype=np.float32)
        out[0, TARGET] = 1.0 - 0.01 * (len(CLASSES) - 1)
        return out


def test_tflite_model_is_used_when_tensorflow_is_missing(tmp_path, monkeypatch):
    tfl = tmp_path / "krishimitra_mobilenetv2.tflite"
    tfl.write_bytes(b"fake")
    names = tmp_path / "class_names.json"
    names.write_text(json.dumps(CLASSES), encoding="utf-8")

    fake_pkg = types.ModuleType("ai_edge_litert")
    fake_mod = types.ModuleType("ai_edge_litert.interpreter")
    fake_mod.Interpreter = FakeInterpreter
    monkeypatch.setitem(sys.modules, "ai_edge_litert", fake_pkg)
    monkeypatch.setitem(sys.modules, "ai_edge_litert.interpreter", fake_mod)

    patched = type(settings)(force_demo_mode=False, model_path=tmp_path / "missing.keras",
                             tflite_model_path=tfl, class_names_path=names)
    monkeypatch.setattr(clf_module, "settings", patched)

    clf = DiseaseClassifier()
    clf.load()
    assert not clf.demo_mode, clf.reason
    assert clf.engine == "tflite"
    assert clf.status()["model_file"] == tfl.name

    result = clf.predict(load_image(make_leaf_jpeg()))
    assert result["class_name"] == "Tomato___Late_blight"
    assert result["demo_mode"] is False
    assert len(result["top3"]) == 3


def test_demo_mode_reason_when_no_model(tmp_path, monkeypatch):
    patched = type(settings)(force_demo_mode=False, model_path=tmp_path / "a.keras",
                             tflite_model_path=tmp_path / "b.tflite")
    monkeypatch.setattr(clf_module, "settings", patched)
    clf = DiseaseClassifier()
    clf.load()
    assert clf.demo_mode and "no model file found" in clf.reason
