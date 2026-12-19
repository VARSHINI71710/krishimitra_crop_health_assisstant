"""Download the PlantVillage images KrishiMitra needs.

Option 1 (default, no account needed): official GitHub repository
    python ml/download_dataset.py
    Uses a "sparse" git checkout, so only the 19 class folders we train on
    (colour images, ~600-800 MB) are downloaded instead of the whole repo.

Option 2: Kaggle (needs a free account + API token in ~/.kaggle/kaggle.json)
    pip install kaggle
    python ml/download_dataset.py --source kaggle

Afterwards the script checks the folder and prints how many images each class has.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dataset_utils import canonical_classes, collect_files, find_class_root, summary  # noqa: E402

DEFAULT_OUT = Path(__file__).resolve().parent / "dataset"
GITHUB_URL = "https://github.com/spMohanty/PlantVillage-Dataset.git"
KAGGLE_SLUG = "abdallahalidev/plantvillage-dataset"


def run(cmd: list[str], cwd: Path | None = None) -> None:
    print("  $", " ".join(f'"{c}"' if " " in c else c for c in cmd))
    result = subprocess.run(cmd, cwd=cwd)
    if result.returncode != 0:
        sys.exit(f"Command failed (exit code {result.returncode}). See the message above.")


def from_github(out: Path) -> Path:
    if not shutil.which("git"):
        sys.exit("git is not installed. Install it from https://git-scm.com or use --source kaggle.")
    repo = out / "PlantVillage-Dataset"
    if not (repo / ".git").exists():
        out.mkdir(parents=True, exist_ok=True)
        print("Cloning repository metadata (images come in the next step)...")
        run(["git", "clone", "--depth", "1", "--filter=blob:none", "--sparse", GITHUB_URL, str(repo)])
    folders = [f"raw/color/{c}" for c in canonical_classes()]
    print(f"Downloading {len(folders)} class folders (this can take 5-20 minutes)...")
    run(["git", "sparse-checkout", "set", *folders], cwd=repo)
    return repo


def from_kaggle(out: Path) -> Path:
    if not shutil.which("kaggle"):
        sys.exit("Kaggle CLI not found. Run: pip install kaggle\n"
                 "Then put your API token in ~/.kaggle/kaggle.json (Kaggle > Settings > Create New Token).")
    out.mkdir(parents=True, exist_ok=True)
    print("Downloading from Kaggle (~2 GB, includes all 38 classes)...")
    run(["kaggle", "datasets", "download", "-d", KAGGLE_SLUG, "-p", str(out), "--unzip"])
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", choices=["github", "kaggle"], default="github")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help="where to save the dataset")
    args = ap.parse_args()

    base = from_github(args.out) if args.source == "github" else from_kaggle(args.out)

    root = find_class_root(base)
    paths, labels, classes, missing = collect_files(root)
    print(f"\nDataset ready at: {root}\n")
    print(summary(labels, classes))
    if missing:
        print("\nWARNING: these classes were not found:", ", ".join(missing))
    print(f"\nNext step:\n  python ml/train.py --data-dir \"{root}\"")


if __name__ == "__main__":
    main()
