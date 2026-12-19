"""Tests for ml/dataset_utils.py (folder discovery, name matching, splitting)."""
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "ml"))
import dataset_utils as du  # noqa: E402


def _make_tree(root: Path, names: list[str], n: int = 10) -> None:
    for name in names:
        d = root / name
        d.mkdir(parents=True)
        for i in range(n):
            Image.new("RGB", (8, 8), (0, 120, 0)).save(d / f"img_{i}.JPG")


def test_name_variants_match():
    k = du.norm_key
    assert k("Corn_(maize)___Common_rust_") == k("Corn___Common_rust")
    assert k("Pepper,_bell___Bacterial_spot") == k("Pepper__bell___Bacterial_spot")
    assert k("Tomato___Spider_mites Two-spotted_spider_mite") == k("Tomato_Spider_mites_Two_spotted_spider_mite")
    assert k("Tomato___Tomato_Yellow_Leaf_Curl_Virus") == k("Tomato__Tomato_YellowLeaf__Curl_Virus")


def test_finds_color_folder_and_ignores_others(tmp_path):
    classes = du.canonical_classes()
    _make_tree(tmp_path / "raw" / "color", classes, n=10)
    _make_tree(tmp_path / "raw" / "grayscale", classes, n=2)
    _make_tree(tmp_path / "raw" / "color", ["Apple___Apple_scab"], n=3)   # class we don't use
    root = du.find_class_root(tmp_path)
    assert root == tmp_path / "raw" / "color"

    paths, labels, names, missing = du.collect_files(root)
    assert not missing and names == classes
    assert len(paths) == 10 * len(classes)          # apple images ignored

    splits = du.stratified_split(paths, labels)
    assert len(splits["test"][0]) == len(classes)   # 1 per class (10%)
    assert set(splits["train"][1]) == set(range(len(classes)))
    all_paths = splits["train"][0] + splits["val"][0] + splits["test"][0]
    assert len(set(all_paths)) == len(paths)        # no image in two splits


def test_alternate_spelling_dataset(tmp_path):
    alt = [c.replace("Corn_(maize)", "Corn").replace("Pepper,_bell", "Pepper__bell") for c in du.canonical_classes()]
    _make_tree(tmp_path / "train", alt, n=3)
    paths, labels, names, missing = du.collect_files(du.find_class_root(tmp_path), limit_per_class=2)
    assert not missing
    assert len(paths) == 2 * len(names)


def test_class_weights_favour_rare_classes():
    w = du.class_weights([0] * 90 + [1] * 10, 2)
    assert w[1] > w[0]
