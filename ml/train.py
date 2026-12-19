"""Train the KrishiMitra crop disease model (MobileNetV2 transfer learning).

Quick start (from the project root):
    pip install -r ml/requirements-train.txt
    python ml/download_dataset.py
    python ml/train.py

Smoke test on a laptop CPU in ~5 minutes (low accuracy, just checks everything works):
    python ml/train.py --quick

Outputs (in models/ by default, exactly where the app looks for them):
    krishimitra_mobilenetv2.keras   the trained model (preprocessing included)
    class_names.json                class order used by the model
    metrics.json                    test accuracy + per-class precision/recall/F1
    training_history.json           loss/accuracy per epoch
    confusion_matrix.png, training_curves.png   (if matplotlib is installed)
    krishimitra_mobilenetv2.tflite  small model for free servers (Render) and a future Android app

Training has two phases:
  1. Train only the new classifier head on top of frozen ImageNet weights (fast).
  2. Fine-tune the top layers of MobileNetV2 with a small learning rate (better accuracy).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dataset_utils import (  # noqa: E402
    ROOT, class_weights, collect_files, find_class_root, stratified_split, summary,
)

MODEL_NAME = "krishimitra_mobilenetv2"


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Train the KrishiMitra disease model")
    ap.add_argument("--data-dir", type=Path, default=ROOT / "ml" / "dataset",
                    help="folder containing the PlantVillage class folders (searched recursively)")
    ap.add_argument("--output-dir", type=Path, default=ROOT / "models")
    ap.add_argument("--img-size", type=int, default=224, help="input size (the app reads it from the model)")
    ap.add_argument("--batch-size", type=int, default=32)
    ap.add_argument("--epochs", type=int, default=6, help="phase 1: classifier head only")
    ap.add_argument("--fine-tune-epochs", type=int, default=6, help="phase 2: fine-tuning")
    ap.add_argument("--fine-tune-layers", type=int, default=40, help="top MobileNetV2 layers to unfreeze")
    ap.add_argument("--lr", type=float, default=1e-3)
    ap.add_argument("--fine-tune-lr", type=float, default=1e-5)
    ap.add_argument("--limit-per-class", type=int, default=None, help="use at most N images per class")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--no-tflite", dest="tflite", action="store_false",
                    help="skip the TensorFlow Lite export (it is exported by default; Render needs it)")
    ap.add_argument("--tflite", action="store_true", help=argparse.SUPPRESS)  # kept for old commands
    ap.add_argument("--quick", action="store_true",
                    help="fast smoke test: 60 images/class, 1+1 epochs, 160 px")
    args = ap.parse_args()
    if args.quick:
        args.limit_per_class = args.limit_per_class or 60
        args.epochs, args.fine_tune_epochs = 1, 1
        args.img_size = 160
        print("QUICK MODE: results will NOT be accurate. Use it only to test the pipeline.")
    return args


# ---------------------------------------------------------------- data ----
def make_dataset(tf, paths, labels, img_size, batch_size, training, seed):
    autotune = tf.data.AUTOTUNE

    def load(path, label):
        raw = tf.io.read_file(path)
        img = tf.image.decode_image(raw, channels=3, expand_animations=False)
        img = tf.image.resize(img, [img_size, img_size])
        img.set_shape([img_size, img_size, 3])
        return tf.cast(img, tf.float32), label

    ds = tf.data.Dataset.from_tensor_slices((paths, labels))
    if training:
        ds = ds.shuffle(len(paths), seed=seed, reshuffle_each_iteration=True)
    ds = ds.map(load, num_parallel_calls=autotune)

    if training:
        # Augmentation makes the model more robust to real field photos
        # (different angles, lighting and zoom than the lab images).
        augment = tf.keras.Sequential([
            tf.keras.layers.RandomFlip("horizontal_and_vertical", seed=seed),
            tf.keras.layers.RandomRotation(0.15, seed=seed),
            tf.keras.layers.RandomZoom(0.15, seed=seed),
            tf.keras.layers.RandomTranslation(0.1, 0.1, seed=seed),
            tf.keras.layers.RandomContrast(0.2, seed=seed),
            tf.keras.layers.RandomBrightness(0.2, value_range=(0, 255), seed=seed),
        ], name="augmentation")
        ds = ds.batch(batch_size).map(lambda x, y: (augment(x, training=True), y),
                                      num_parallel_calls=autotune)
    else:
        ds = ds.batch(batch_size)
    return ds.prefetch(autotune)


# --------------------------------------------------------------- model ----
def build_model(tf, num_classes, img_size):
    layers = tf.keras.layers
    inputs = tf.keras.Input(shape=(img_size, img_size, 3), name="image")
    # MobileNetV2 expects pixels in [-1, 1]. Doing it INSIDE the model means the
    # app can send raw 0-255 pixels and can never get the preprocessing wrong.
    x = layers.Rescaling(1.0 / 127.5, offset=-1.0, name="preprocess")(inputs)
    base = tf.keras.applications.MobileNetV2(
        input_shape=(img_size, img_size, 3), include_top=False, weights="imagenet")
    base.trainable = False
    x = base(x, training=False)       # keep BatchNorm in inference mode (important for fine-tuning)
    x = layers.GlobalAveragePooling2D(name="pool")(x)
    x = layers.Dropout(0.3, name="dropout")(x)
    outputs = layers.Dense(num_classes, activation="softmax", name="predictions")(x)
    return tf.keras.Model(inputs, outputs, name=MODEL_NAME), base


def callbacks(tf, out_dir: Path, phase: str):
    return [
        tf.keras.callbacks.ModelCheckpoint(
            str(out_dir / f"{MODEL_NAME}_best.keras"), monitor="val_accuracy",
            save_best_only=True, verbose=1),
        tf.keras.callbacks.EarlyStopping(monitor="val_loss", patience=3, restore_best_weights=True, verbose=1),
        tf.keras.callbacks.ReduceLROnPlateau(monitor="val_loss", factor=0.3, patience=1, min_lr=1e-7, verbose=1),
        tf.keras.callbacks.CSVLogger(str(out_dir / f"training_log_{phase}.csv")),
    ]


# ---------------------------------------------------------- evaluation ----
def per_class_metrics(y_true: np.ndarray, y_pred: np.ndarray, classes: list[str]) -> dict:
    n = len(classes)
    cm = np.zeros((n, n), dtype=int)
    for t, p in zip(y_true, y_pred):
        cm[t, p] += 1
    report = {}
    for i, c in enumerate(classes):
        tp = cm[i, i]
        precision = tp / cm[:, i].sum() if cm[:, i].sum() else 0.0
        recall = tp / cm[i, :].sum() if cm[i, :].sum() else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        report[c] = {"precision": round(float(precision), 4), "recall": round(float(recall), 4),
                     "f1": round(float(f1), 4), "support": int(cm[i, :].sum())}
    macro_f1 = float(np.mean([r["f1"] for r in report.values() if r["support"]]))
    return {"confusion_matrix": cm.tolist(), "per_class": report, "macro_f1": round(macro_f1, 4)}


def save_plots(out_dir: Path, history: dict, cm: list[list[int]], classes: list[str]) -> None:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib not installed: skipping plots")
        return

    fig, axes = plt.subplots(1, 2, figsize=(11, 4))
    for ax, key in zip(axes, ["accuracy", "loss"]):
        ax.plot(history.get(key, []), label="train")
        ax.plot(history.get(f"val_{key}", []), label="validation")
        if history.get("phase2_start"):
            ax.axvline(history["phase2_start"] - 0.5, color="grey", linestyle="--", label="fine-tuning starts")
        ax.set_title(key.capitalize())
        ax.set_xlabel("epoch")
        ax.legend()
    fig.tight_layout()
    fig.savefig(out_dir / "training_curves.png", dpi=120)
    plt.close(fig)

    short = [c.replace("Corn_(maize)", "Maize").replace("Pepper,_bell", "Pepper").replace("___", ": ")
              .replace("_", " ")[:32] for c in classes]
    cm_arr = np.array(cm, dtype=float)
    row_sums = cm_arr.sum(axis=1, keepdims=True)
    norm = np.divide(cm_arr, row_sums, out=np.zeros_like(cm_arr), where=row_sums > 0)
    fig, ax = plt.subplots(figsize=(12, 10))
    im = ax.imshow(norm, cmap="Greens", vmin=0, vmax=1)
    ax.set_xticks(range(len(classes)), short, rotation=75, ha="right", fontsize=8)
    ax.set_yticks(range(len(classes)), short, fontsize=8)
    ax.set_xlabel("Predicted")
    ax.set_ylabel("True")
    ax.set_title("Confusion matrix (share of each true class)")
    fig.colorbar(im, ax=ax, fraction=0.046)
    fig.tight_layout()
    fig.savefig(out_dir / "confusion_matrix.png", dpi=120)
    plt.close(fig)


# ---------------------------------------------------------------- main ----
def main() -> None:
    args = parse_args()
    started = time.time()

    # 1. Find and split the data (pure Python, fails fast before loading TensorFlow)
    class_root = find_class_root(args.data_dir)
    paths, labels, classes, missing = collect_files(class_root, args.limit_per_class, args.seed)
    if missing:
        sys.exit(f"These classes are missing from {class_root}:\n  " + "\n  ".join(missing)
                 + "\nRe-run: python ml/download_dataset.py")
    splits = stratified_split(paths, labels, seed=args.seed)
    print(f"Images found in {class_root}:\n{summary(labels, classes)}")
    print(f"Split -> train {len(splits['train'][0])}, val {len(splits['val'][0])}, "
          f"test {len(splits['test'][0])}")

    # 2. TensorFlow setup
    import tensorflow as tf
    tf.keras.utils.set_random_seed(args.seed)
    gpus = tf.config.list_physical_devices("GPU")
    print(f"TensorFlow {tf.__version__} | GPU: {'yes (' + str(len(gpus)) + ')' if gpus else 'no (CPU, slower)'}")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    train_ds = make_dataset(tf, *splits["train"], args.img_size, args.batch_size, True, args.seed)
    val_ds = make_dataset(tf, *splits["val"], args.img_size, args.batch_size, False, args.seed)
    test_ds = make_dataset(tf, *splits["test"], args.img_size, args.batch_size, False, args.seed)
    weights = class_weights(splits["train"][1], len(classes))

    model, base = build_model(tf, len(classes), args.img_size)

    # 3. Phase 1: train the new head
    print("\n=== Phase 1: training the classifier head ===")
    model.compile(optimizer=tf.keras.optimizers.Adam(args.lr),
                  loss="sparse_categorical_crossentropy", metrics=["accuracy"])
    h1 = model.fit(train_ds, validation_data=val_ds, epochs=args.epochs,
                   class_weight=weights, callbacks=callbacks(tf, args.output_dir, "phase1"))

    # 4. Phase 2: fine-tune the top of MobileNetV2
    history = {k: list(map(float, v)) for k, v in h1.history.items()}
    if args.fine_tune_epochs > 0:
        print(f"\n=== Phase 2: fine-tuning the top {args.fine_tune_layers} layers ===")
        base.trainable = True
        for layer in base.layers[:-args.fine_tune_layers]:
            layer.trainable = False
        for layer in base.layers:  # BatchNorm layers stay frozen
            if isinstance(layer, tf.keras.layers.BatchNormalization):
                layer.trainable = False
        model.compile(optimizer=tf.keras.optimizers.Adam(args.fine_tune_lr),
                      loss="sparse_categorical_crossentropy", metrics=["accuracy"])
        h2 = model.fit(train_ds, validation_data=val_ds, epochs=args.fine_tune_epochs,
                       class_weight=weights, callbacks=callbacks(tf, args.output_dir, "phase2"))
        history["phase2_start"] = len(history.get("loss", []))
        for k, v in h2.history.items():
            history.setdefault(k, []).extend(map(float, v))

    # 5. Evaluate on the held-out test set (never seen during training)
    print("\n=== Evaluating on the test set ===")
    y_true = np.array(splits["test"][1])
    probs = model.predict(test_ds, verbose=0)
    y_pred = probs.argmax(axis=1)
    acc = float((y_pred == y_true).mean())
    top3 = float(np.mean([t in np.argsort(p)[-3:] for t, p in zip(y_true, probs)]))
    detail = per_class_metrics(y_true, y_pred, classes)

    # 6. Save everything the app needs
    model_path = args.output_dir / f"{MODEL_NAME}.keras"
    model.save(model_path)
    with (args.output_dir / "class_names.json").open("w", encoding="utf-8") as f:
        json.dump(classes, f, indent=2)
    metrics = {
        "test_accuracy": round(acc, 4), "test_top3_accuracy": round(top3, 4),
        "macro_f1": detail["macro_f1"], "img_size": args.img_size,
        "num_train": len(splits["train"][0]), "num_val": len(splits["val"][0]),
        "num_test": len(splits["test"][0]), "quick_mode": args.quick,
        "minutes": round((time.time() - started) / 60, 1),
        "per_class": detail["per_class"], "confusion_matrix": detail["confusion_matrix"],
        "classes": classes,
    }
    (args.output_dir / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    (args.output_dir / "training_history.json").write_text(json.dumps(history, indent=2), encoding="utf-8")
    save_plots(args.output_dir, history, detail["confusion_matrix"], classes)
    (args.output_dir / f"{MODEL_NAME}_best.keras").unlink(missing_ok=True)  # final model replaces it

    # 7. Check the saved file loads and predicts the same (exactly what the app does)
    reloaded = tf.keras.models.load_model(model_path, compile=False)
    sample = next(iter(test_ds))[0][:4]
    same = np.allclose(model(sample, training=False), reloaded(sample, training=False), atol=1e-4)
    print("Reload check:", "OK" if same else "MISMATCH (re-run training)")

    if args.tflite:
        converter = tf.lite.TFLiteConverter.from_keras_model(model)
        converter.optimizations = [tf.lite.Optimize.DEFAULT]
        tfl = args.output_dir / f"{MODEL_NAME}.tflite"
        tfl.write_bytes(converter.convert())
        # Check the small model gives the same answers as the full one
        interp = tf.lite.Interpreter(model_path=str(tfl))
        interp.allocate_tensors()
        i_idx, o_idx = interp.get_input_details()[0]["index"], interp.get_output_details()[0]["index"]
        agree = 0
        sample_np = sample.numpy()
        full = model(sample, training=False).numpy().argmax(axis=1)
        for k in range(len(sample_np)):
            interp.set_tensor(i_idx, sample_np[k:k + 1].astype(np.float32))
            interp.invoke()
            agree += int(interp.get_tensor(o_idx).argmax() == full[k])
        print(f"TFLite model: {tfl} ({tfl.stat().st_size / 1e6:.1f} MB), "
              f"agrees with full model on {agree}/{len(sample_np)} test images")

    print("\n" + "=" * 60)
    print(f"Test accuracy : {acc:.2%}   (top-3: {top3:.2%}, macro F1: {detail['macro_f1']:.3f})")
    worst = sorted(detail["per_class"].items(), key=lambda kv: kv[1]["f1"])[:3]
    print("Weakest classes:", ", ".join(f"{c} (F1 {m['f1']:.2f})" for c, m in worst))
    print(f"Model saved   : {model_path} ({model_path.stat().st_size / 1e6:.1f} MB)")
    print("Restart the app (uvicorn app.main:app --reload): demo mode switches off automatically.")
    print("=" * 60)


if __name__ == "__main__":
    main()
