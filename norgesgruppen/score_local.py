"""Score predictions locally using the competition's formula.

Computes both detection mAP (category-agnostic) and classification mAP,
then combines them: Score = 0.7 × detection_mAP + 0.3 × classification_mAP.

Usage:
    # First, generate predictions with run.py:
    python norgesgruppen/run.py --input norgesgruppen-data/split/images/val --output predictions.json

    # Then score them:
    python norgesgruppen/score_local.py
    python norgesgruppen/score_local.py --predictions path/to/predictions.json
"""

import argparse
import json
import tempfile
from pathlib import Path

import numpy as np
from pycocotools.coco import COCO
from pycocotools.cocoeval import COCOeval

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ANNOTATIONS = PROJECT_ROOT / "norgesgruppen-data" / "train" / "annotations.json"
VAL_IMAGES_DIR = PROJECT_ROOT / "norgesgruppen-data" / "split" / "images" / "val"
DEFAULT_PREDICTIONS = PROJECT_ROOT / "predictions.json"

MAX_DETS = 300


def build_val_ground_truth() -> dict:
    """Build a COCO ground truth dict containing only val images."""
    with open(ANNOTATIONS) as f:
        full_coco = json.load(f)

    val_filenames = (
        {p.name for p in VAL_IMAGES_DIR.glob("*.jpg")}
        | {p.name for p in VAL_IMAGES_DIR.glob("*.jpeg")}
    )
    val_images = [img for img in full_coco["images"] if img["file_name"] in val_filenames]
    val_image_ids = {img["id"] for img in val_images}
    val_annotations = [ann for ann in full_coco["annotations"] if ann["image_id"] in val_image_ids]

    return {
        "images": val_images,
        "annotations": val_annotations,
        "categories": full_coco["categories"],
    }


def compute_map(coco_eval: COCOeval) -> float:
    """Extract mAP from COCOeval results directly from the precision array."""
    precision = coco_eval.eval["precision"]
    # precision shape: [T, R, K, A, M] = [iouThrs, recThrs, catIds, areaRng, maxDets]
    # We want: IoU=0.5 (index 0), all recall thresholds, all categories, all areas, last maxDets
    ap_per_category = precision[0, :, :, 0, -1]  # [R, K]
    # Mean over recall thresholds per category, then mean over categories
    ap_per_cat = np.mean(ap_per_category, axis=0)  # [K]
    # Filter out categories with no ground truth (AP = -1)
    valid = ap_per_cat > -1
    if not valid.any():
        return 0.0
    return float(np.mean(ap_per_cat[valid]))


def evaluate_classification(gt_coco: COCO, predictions: list[dict]) -> float:
    """Standard mAP@0.5 — correct box AND correct category."""
    if not predictions:
        return 0.0
    dt_coco = gt_coco.loadRes(predictions)
    coco_eval = COCOeval(gt_coco, dt_coco, "bbox")
    coco_eval.params.iouThrs = [0.5]
    coco_eval.params.maxDets = [MAX_DETS]
    coco_eval.evaluate()
    coco_eval.accumulate()
    return compute_map(coco_eval)


def evaluate_detection(gt_coco: COCO, predictions: list[dict]) -> float:
    """Detection-only mAP@0.5 — correct box, category ignored."""
    if not predictions:
        return 0.0

    gt_dict = gt_coco.dataset.copy()
    gt_dict["annotations"] = [
        {**ann, "category_id": 0} for ann in gt_dict["annotations"]
    ]
    gt_dict["categories"] = [{"id": 0, "name": "product", "supercategory": "product"}]
    det_predictions = [{**p, "category_id": 0} for p in predictions]

    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        json.dump(gt_dict, f)
        gt_path = f.name

    gt_single = COCO(gt_path)
    dt_single = gt_single.loadRes(det_predictions)

    coco_eval = COCOeval(gt_single, dt_single, "bbox")
    coco_eval.params.iouThrs = [0.5]
    coco_eval.params.maxDets = [MAX_DETS]
    coco_eval.evaluate()
    coco_eval.accumulate()
    result = compute_map(coco_eval)

    Path(gt_path).unlink()
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--predictions", type=str, default=str(DEFAULT_PREDICTIONS))
    args = parser.parse_args()

    predictions_path = Path(args.predictions)
    if not predictions_path.exists():
        print(f"Predictions not found at {predictions_path}")
        print("Run this first:")
        print("  python norgesgruppen/run.py --input norgesgruppen-data/split/images/val --output predictions.json")
        raise SystemExit(1)

    with open(predictions_path) as f:
        predictions = json.load(f)
    print(f"Loaded {len(predictions)} predictions from {predictions_path}")

    print("Building val ground truth...")
    val_gt = build_val_ground_truth()
    print(f"  {len(val_gt['images'])} images, {len(val_gt['annotations'])} annotations")

    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        json.dump(val_gt, f)
        gt_path = f.name

    gt_coco = COCO(gt_path)

    print("\nComputing classification mAP@0.5 (box + correct category)...")
    cls_map = evaluate_classification(gt_coco, predictions)

    print("Computing detection mAP@0.5 (box only, category ignored)...")
    det_map = evaluate_detection(gt_coco, predictions)

    score = 0.7 * det_map + 0.3 * cls_map

    print("\n" + "=" * 50)
    print(f"Detection mAP@0.5:       {det_map:.4f}  (x 0.7 = {0.7 * det_map:.4f})")
    print(f"Classification mAP@0.5:  {cls_map:.4f}  (x 0.3 = {0.3 * cls_map:.4f})")
    print(f"Estimated competition score: {score:.4f}")
    print(f"(maxDets={MAX_DETS})")
    print("=" * 50)

    Path(gt_path).unlink()


if __name__ == "__main__":
    main()
