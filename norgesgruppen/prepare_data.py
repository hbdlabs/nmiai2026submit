"""Convert COCO annotations to YOLO format and split into train/val."""

import json
import random
import shutil
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent / "norgesgruppen-data"
ANNOTATIONS = BASE / "train" / "annotations.json"
IMAGES_DIR = BASE / "train" / "images"
SPLIT_DIR = BASE / "split"
VAL_RATIO = 0.05  # minimal val set — train on almost everything
SEED = 42


def convert_coco_to_yolo(coco: dict, output_dir: Path) -> None:
    """Convert COCO JSON annotations to YOLO txt format."""
    images = {img["id"]: img for img in coco["images"]}

    annotations_by_image: dict[int, list] = {}
    for ann in coco["annotations"]:
        annotations_by_image.setdefault(ann["image_id"], []).append(ann)

    output_dir.mkdir(parents=True, exist_ok=True)

    for img_id, img_info in images.items():
        img_w = img_info["width"]
        img_h = img_info["height"]
        label_name = Path(img_info["file_name"]).stem + ".txt"

        lines = []
        for ann in annotations_by_image.get(img_id, []):
            cat_id = ann["category_id"]
            x, y, w, h = ann["bbox"]

            x_center = min(max((x + w / 2) / img_w, 0.0), 1.0)
            y_center = min(max((y + h / 2) / img_h, 0.0), 1.0)
            w_norm = min(max(w / img_w, 0.0), 1.0)
            h_norm = min(max(h / img_h, 0.0), 1.0)

            lines.append(
                f"{cat_id} {x_center:.6f} {y_center:.6f} {w_norm:.6f} {h_norm:.6f}"
            )

        (output_dir / label_name).write_text("\n".join(lines) + ("\n" if lines else ""))

    print(f"Converted {len(images)} images to YOLO labels in {output_dir}")


def split_dataset(image_files: list[str], labels_dir: Path) -> None:
    """Split images and labels into train/val directories."""
    random.seed(SEED)
    shuffled = image_files.copy()
    random.shuffle(shuffled)

    split_idx = int(len(shuffled) * (1 - VAL_RATIO))
    splits = {"train": shuffled[:split_idx], "val": shuffled[split_idx:]}

    for split_name, files in splits.items():
        img_out = SPLIT_DIR / "images" / split_name
        lbl_out = SPLIT_DIR / "labels" / split_name
        img_out.mkdir(parents=True, exist_ok=True)
        lbl_out.mkdir(parents=True, exist_ok=True)

        for fname in files:
            shutil.copy2(IMAGES_DIR / fname, img_out / fname)
            lbl_file = Path(fname).stem + ".txt"
            src_label = labels_dir / lbl_file
            if src_label.exists():
                shutil.copy2(src_label, lbl_out / lbl_file)

        print(f"  {split_name}: {len(files)} images")


def generate_dataset_yaml(coco: dict) -> None:
    """Generate dataset.yaml for ultralytics training."""
    categories = sorted(coco["categories"], key=lambda c: c["id"])

    lines = [
        f"path: {SPLIT_DIR.resolve()}",
        "train: images/train",
        "val: images/val",
        "",
        f"nc: {len(categories)}",
        "names:",
    ]
    for cat in categories:
        name = cat["name"].replace('"', '\\"')
        lines.append(f'  {cat["id"]}: "{name}"')

    yaml_path = SPLIT_DIR / "dataset.yaml"
    yaml_path.write_text("\n".join(lines) + "\n")
    print(f"Dataset YAML written to {yaml_path}")


def main() -> None:
    print("Loading annotations...")
    with open(ANNOTATIONS) as f:
        coco = json.load(f)

    print(f"  {len(coco['images'])} images, {len(coco['annotations'])} annotations, "
          f"{len(coco['categories'])} categories")

    # Clean previous split
    if SPLIT_DIR.exists():
        shutil.rmtree(SPLIT_DIR)

    # Step 1: Convert to YOLO format
    labels_dir = BASE / "train" / "labels"
    print("\nConverting COCO to YOLO format...")
    convert_coco_to_yolo(coco, labels_dir)

    # Step 2: Split into train/val
    image_files = [img["file_name"] for img in coco["images"]]
    print(f"\nSplitting {len(image_files)} images ({VAL_RATIO:.0%} val)...")
    split_dataset(image_files, labels_dir)

    # Step 3: Generate dataset.yaml
    print("\nGenerating dataset.yaml...")
    generate_dataset_yaml(coco)

    print("\nDone! Ready to train.")


if __name__ == "__main__":
    main()
