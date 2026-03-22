"""Train YOLOv8x on the NorgesGruppen shelf dataset.

Training run 2 improvements over run 1:
- Train on 236/248 images (5% val) instead of 198/248 (20% val)
- Stronger augmentation: copy_paste, higher mixup, erasing
- Multi-scale training for better scale robustness
- 200 epochs with patience=30
"""

from pathlib import Path

from ultralytics import YOLO

SPLIT_DIR = Path(__file__).resolve().parent.parent / "norgesgruppen-data" / "split"
DATASET_YAML = SPLIT_DIR / "dataset.yaml"


def train() -> None:
    model = YOLO("yolov8x.pt")

    model.train(
        data=str(DATASET_YAML),
        imgsz=1280,
        epochs=200,
        batch=-1,        # auto-select based on available memory
        patience=30,     # early stopping — more patience for longer training
        # Augmentation — stronger than run 1
        degrees=0.0,     # no rotation, products are always upright
        flipud=0.0,      # no vertical flip, shelves are always upright
        fliplr=0.5,      # horizontal flip is fine
        mosaic=1.0,      # combine 4 images — critical for small dataset
        mixup=0.3,       # blend two images — increased from 0.15
        copy_paste=0.3,  # copy objects between images — new
        scale=0.5,       # scale variation
        erasing=0.5,     # random erasing — increased from 0.4
        # Multi-scale training
        multi_scale=True, # train at varying resolutions for robustness
        # Output
        project="runs/detect",
        name="norgesgruppen_v2",
        exist_ok=True,
        save=True,
        save_period=10,
        val=True,
        plots=True,
        device="",       # auto: CUDA > MPS > CPU
    )

    print(f"\nBest weights: runs/detect/norgesgruppen_v2/weights/best.pt")


if __name__ == "__main__":
    if not DATASET_YAML.exists():
        print(f"Dataset not found at {DATASET_YAML}")
        print("Run prepare_data.py first.")
        raise SystemExit(1)
    train()
