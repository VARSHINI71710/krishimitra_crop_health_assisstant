"""Dataset helpers for training (pure Python: no TensorFlow needed).

PlantVillage copies on GitHub, Kaggle and elsewhere spell folder names a little
differently (e.g. "Corn_(maize)___Common_rust_" vs "Corn___Common_rust",
"Pepper,_bell___Bacterial_spot" vs "Pepper__bell___Bacterial_spot").
We normalise every name to a simple key so any copy of the dataset works,
and always save the model with the app's canonical class names.
"""
from __future__ import annotations

import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CANONICAL_CLASSES_FILE = ROOT / "app" / "data" / "class_names.json"
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
SKIP_VARIANTS = ("grayscale", "segmented")   # PlantVillage also ships these versions


def canonical_classes() -> list[str]:
    """The 19 classes KrishiMitra uses, in a fixed (alphabetical) order."""
    with CANONICAL_CLASSES_FILE.open(encoding="utf-8") as f:
        return sorted(json.load(f))


def norm_key(name: str) -> str:
    """'Corn_(maize)___Common_rust_' -> 'corncommonrust'."""
    key = re.sub(r"[^a-z0-9]", "", name.lower())
    return key.replace("cornmaize", "corn")


def _count_class_dirs(folder: Path, wanted: set[str]) -> int:
    try:
        return sum(1 for d in folder.iterdir() if d.is_dir() and norm_key(d.name) in wanted)
    except OSError:
        return 0


def find_class_root(data_dir: Path) -> Path:
    """Find the folder whose sub-folders are the class folders.

    Searches data_dir recursively and picks the folder containing the most
    of our classes, preferring 'color' images and skipping grayscale/segmented.
    """
    data_dir = Path(data_dir)
    if not data_dir.exists():
        raise FileNotFoundError(f"Dataset folder not found: {data_dir}")
    wanted = {norm_key(c) for c in canonical_classes()}

    candidates = [data_dir] + [p for p in data_dir.rglob("*") if p.is_dir()]
    best, best_score = None, (0, 0)
    for folder in candidates:
        lowered = str(folder).lower()
        if any(v in lowered for v in SKIP_VARIANTS):
            continue
        n = _count_class_dirs(folder, wanted)
        # Prefer more matching classes; break ties in favour of 'color' / 'train' folders
        score = (n, int("color" in lowered) + int("train" in lowered))
        if score > best_score:
            best, best_score = folder, score
    if best is None or best_score[0] == 0:
        raise FileNotFoundError(
            f"No PlantVillage class folders found under {data_dir}. "
            "Run: python ml/download_dataset.py"
        )
    return best


def collect_files(class_root: Path, limit_per_class: int | None = None,
                  seed: int = 42) -> tuple[list[str], list[int], list[str], list[str]]:
    """Return (file_paths, label_ids, class_names, missing_classes)."""
    classes = canonical_classes()
    index = {norm_key(c): i for i, c in enumerate(classes)}
    per_class: dict[int, list[str]] = defaultdict(list)

    for d in sorted(Path(class_root).iterdir()):
        if not d.is_dir() or norm_key(d.name) not in index:
            continue
        label = index[norm_key(d.name)]
        files = sorted(str(p) for p in d.iterdir() if p.suffix.lower() in IMAGE_EXTS)
        per_class[label].extend(files)

    rng = random.Random(seed)
    paths, labels = [], []
    for label, files in sorted(per_class.items()):
        if limit_per_class:
            files = rng.sample(files, min(limit_per_class, len(files)))
        paths.extend(files)
        labels.extend([label] * len(files))

    missing = [c for i, c in enumerate(classes) if i not in per_class]
    return paths, labels, classes, missing


def stratified_split(paths: list[str], labels: list[int], val_frac: float = 0.1,
                     test_frac: float = 0.1, seed: int = 42):
    """Split each class separately so every class appears in train, val and test."""
    by_class: dict[int, list[str]] = defaultdict(list)
    for p, y in zip(paths, labels):
        by_class[y].append(p)

    rng = random.Random(seed)
    splits = {"train": ([], []), "val": ([], []), "test": ([], [])}
    for y, files in sorted(by_class.items()):
        files = files[:]
        rng.shuffle(files)
        n = len(files)
        n_test = max(1, round(n * test_frac)) if n >= 3 else 0
        n_val = max(1, round(n * val_frac)) if n >= 3 else 0
        parts = {"test": files[:n_test], "val": files[n_test:n_test + n_val],
                 "train": files[n_test + n_val:]}
        for name, chunk in parts.items():
            splits[name][0].extend(chunk)
            splits[name][1].extend([y] * len(chunk))

    for name in splits:  # shuffle classes together
        pairs = list(zip(*splits[name])) if splits[name][0] else []
        rng.shuffle(pairs)
        splits[name] = ([p for p, _ in pairs], [y for _, y in pairs])
    return splits


def class_weights(labels: list[int], num_classes: int) -> dict[int, float]:
    """Balanced weights: rare classes (e.g. potato healthy, 152 images) count more."""
    counts = Counter(labels)
    total = len(labels)
    return {i: round(total / (num_classes * counts[i]), 4) for i in range(num_classes) if counts[i]}


def summary(labels: list[int], classes: list[str]) -> str:
    counts = Counter(labels)
    width = max(len(c) for c in classes)
    lines = [f"  {c:<{width}}  {counts.get(i, 0):>6}" for i, c in enumerate(classes)]
    return "\n".join(lines + [f"  {'TOTAL':<{width}}  {len(labels):>6}"])
