"""Evaluate model locally on the validation set."""

from pathlib import Path

from ultralytics import YOLO

SPLIT_DIR = Path(__file__).resolve().parent.parent / "norgesgruppen-data" / "split"
DATASET_YAML = SPLIT_DIR / "dataset.yaml"
BEST_WEIGHTS = Path(__file__).resolve().parent.parent / "runs" / "detect" / "norgesgruppen" / "weights" / "best.pt"


def evaluate(weights: Path = BEST_WEIGHTS, save_predictions: bool = True) -> None:
    model = YOLO(str(weights))

    # Validate with competition-like settings
    metrics = model.val(
        data=str(DATASET_YAML),
        imgsz=1280,
        conf=0.01,
        iou=0.7,
        max_det=300,
        split="val",
        plots=True,
        save_json=True,  # save COCO-format predictions
    )

    print(f"\nmAP@0.5:      {metrics.box.map50:.4f}")
    print(f"mAP@0.5:0.95: {metrics.box.map:.4f}")
    print(f"Precision:    {metrics.box.mp:.4f}")
    print(f"Recall:       {metrics.box.mr:.4f}")

    # Approximate competition score
    # Detection mAP: we'd need to recompute ignoring classes, but mAP@0.5 is a proxy
    # Classification mAP: this is the standard mAP@0.5
    classification_map = metrics.box.map50
    # Detection mAP is >= classification mAP (class matching is stricter)
    print(f"\nEstimated competition score (lower bound): "
          f"{0.7 * classification_map + 0.3 * classification_map:.4f}")
    print(f"(Detection mAP >= classification mAP, so actual score will be higher)")

    if save_predictions:
        # Run inference on val images with visual output
        val_images = SPLIT_DIR / "images" / "val"
        model.predict(
            source=str(val_images),
            imgsz=1280,
            conf=0.15,
            iou=0.7,
            max_det=300,
            augment=True,
            save=True,
            project="runs/detect",
            name="norgesgruppen_val_predictions",
            exist_ok=True,
        )
        print(f"\nVisual predictions saved to runs/detect/norgesgruppen_val_predictions/")


if __name__ == "__main__":
    if not BEST_WEIGHTS.exists():
        print(f"Weights not found at {BEST_WEIGHTS}")
        print("Run train.py first.")
        raise SystemExit(1)
    evaluate()
