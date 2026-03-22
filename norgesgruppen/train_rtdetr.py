"""Train RT-DETR-l on the NorgesGruppen shelf dataset for ensemble with YOLOv8x.

RT-DETR uses transformers (global attention) while YOLO uses convolutions (local patterns).
They make different errors, so ensembling typically gives +3-5% mAP.

IMPORTANT:
- amp=False is required — AMP causes NaN losses with RT-DETR's bipartite matching
- RT-DETR is heavier than YOLO — batch=2 on L4 at imgsz=1280
- RT-DETR has its own augmentation pipeline — YOLO augmentation params are ignored
"""

from pathlib import Path

from ultralytics import RTDETR

SPLIT_DIR = Path(__file__).resolve().parent.parent / "norgesgruppen-data" / "split"
DATASET_YAML = SPLIT_DIR / "dataset.yaml"


def train() -> None:
    model = RTDETR("rtdetr-l.pt")

    model.train(
        data=str(DATASET_YAML),
        imgsz=1280,
        epochs=200,
        batch=2,          # RT-DETR is heavier than YOLO on L4
        patience=30,      # early stopping
        amp=False,        # CRITICAL: AMP causes NaN losses with RT-DETR
        # Output
        project="runs/detect",
        name="rtdetr",
        exist_ok=True,
        save=True,
        save_period=10,
        val=True,
        plots=True,
        device="",        # auto: CUDA > MPS > CPU
    )

    print("\nBest weights: runs/detect/rtdetr/weights/best.pt")


if __name__ == "__main__":
    if not DATASET_YAML.exists():
        print(f"Dataset not found at {DATASET_YAML}")
        print("Run prepare_data.py first.")
        raise SystemExit(1)
    train()
