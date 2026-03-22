"""Submission entry point for NorgesGruppen object detection.

Competition contract:
    python run.py --input /data/images --output /output/predictions.json

Input:  Directory of JPEG shelf images named img_XXXXX.jpg
Output: JSON array of predictions in COCO format:
        [{"image_id": int, "category_id": int, "bbox": [x,y,w,h], "score": float}, ...]

Runtime: Python 3.11, ultralytics 8.1.0, L4 GPU, 300s total timeout.

Hybrid two-stage pipeline:
    1. YOLO ONNX detection with optional TTA + WBF
    2. For each detection: if YOLO classification confidence is high, trust YOLO.
       Otherwise, fall back to EfficientNet-B0 embedding nearest-neighbor matching.
    This combines YOLO's strong classification on familiar products with
    embedding-based generalization for unfamiliar ones.
"""

import argparse
import json
import re
import time
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort
from ensemble_boxes import weighted_boxes_fusion
from ultralytics import YOLO

# ── Paths (all relative to this file, which sits at zip root) ────────────────
ROOT = Path(__file__).parent
YOLO_PATH = ROOT / "best.onnx"
CLASSIFIER_PATH = ROOT / "classifier.onnx"
GALLERY_PATH = ROOT / "gallery.npy"

# ── Detection settings ───────────────────────────────────────────────────────
IMGSZ = 1280
CONF_THRESHOLD = 0.01   # very low: include all plausible detections
IOU_THRESHOLD = 0.7     # NMS: higher = more boxes survive (dense shelves)
MAX_DETECTIONS = 300
USE_TTA = True           # manual horizontal-flip TTA

# ── Classifier settings ─────────────────────────────────────────────────────
CROP_PAD = 0.10          # 10% padding around each detection crop
CLASSIFIER_SIZE = 224    # EfficientNet-B0 input resolution
BATCH_SIZE = 64          # crops per ONNX inference call
IMAGENET_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
IMAGENET_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)
# Hybrid threshold: if YOLO conf > this, trust YOLO's category; else use embeddings
YOLO_CONF_THRESHOLD = 0.3


def parse_image_id(filename: str) -> int:
    """Extract numeric image ID from filename like img_00042.jpg -> 42."""
    match = re.search(r"(\d+)", filename)
    if match:
        return int(match.group(1))
    msg = f"Cannot extract image_id from {filename}"
    raise ValueError(msg)


def extract_detections(results, img_w: int, img_h: int, flip_horizontal: bool = False):
    """Extract boxes, scores, labels from ultralytics results.

    Returns:
        boxes_norm: normalized [x1,y1,x2,y2] in 0-1 range for WBF
        scores: detection confidence scores
        labels: all 0 for single-class WBF merging
        boxes_pixel: pixel-space [x1,y1,x2,y2] for cropping
        yolo_cats: YOLO's original category predictions
    """
    boxes_norm = []
    scores = []
    labels = []
    boxes_pixel = []
    yolo_cats = []

    for result in results:
        rboxes = result.boxes
        for i in range(len(rboxes)):
            x1, y1, x2, y2 = rboxes.xyxy[i].cpu().tolist()

            if flip_horizontal:
                x1_new = img_w - x2
                x2_new = img_w - x1
                x1, x2 = x1_new, x2_new

            boxes_norm.append([
                x1 / img_w,
                y1 / img_h,
                x2 / img_w,
                y2 / img_h,
            ])
            scores.append(float(rboxes.conf[i].item()))
            labels.append(0)  # single class for WBF merging
            boxes_pixel.append([x1, y1, x2, y2])
            yolo_cats.append(int(rboxes.cls[i].item()))

    return boxes_norm, scores, labels, boxes_pixel, yolo_cats


def crop_and_preprocess(img: np.ndarray, boxes_pixel: list[list[float]]) -> np.ndarray:
    """Crop detections with padding, resize to 224x224, ImageNet-normalize.

    Args:
        img: BGR image (H, W, 3), uint8.
        boxes_pixel: list of [x1, y1, x2, y2] in pixel coordinates.

    Returns:
        np.ndarray of shape (N, 3, 224, 224) float32, ready for ONNX.
    """
    img_h, img_w = img.shape[:2]
    crops = []

    for x1, y1, x2, y2 in boxes_pixel:
        bw = x2 - x1
        bh = y2 - y1
        pad_x = bw * CROP_PAD
        pad_y = bh * CROP_PAD

        # Expand with padding, clamp to image bounds
        cx1 = int(max(0, x1 - pad_x))
        cy1 = int(max(0, y1 - pad_y))
        cx2 = int(min(img_w, x2 + pad_x))
        cy2 = int(min(img_h, y2 + pad_y))

        crop = img[cy1:cy2, cx1:cx2]
        if crop.size == 0:
            # Degenerate box — use a black crop
            crop = np.zeros((CLASSIFIER_SIZE, CLASSIFIER_SIZE, 3), dtype=np.uint8)

        # Resize and convert BGR → RGB
        crop = cv2.resize(crop, (CLASSIFIER_SIZE, CLASSIFIER_SIZE))
        crop = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)

        # Normalize: to 0-1 → subtract mean → divide std
        crop = crop.astype(np.float32) / 255.0
        crop = (crop - IMAGENET_MEAN) / IMAGENET_STD

        # HWC → CHW
        crop = crop.transpose(2, 0, 1)
        crops.append(crop)

    if not crops:
        return np.empty((0, 3, CLASSIFIER_SIZE, CLASSIFIER_SIZE), dtype=np.float32)

    return np.stack(crops, axis=0)


def classify_crops(
    session: ort.InferenceSession,
    gallery: np.ndarray,
    crops: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Run classifier on crops, match against gallery via cosine similarity.

    Args:
        session: ONNX runtime session for EfficientNet-B0.
        gallery: (num_categories, 1280) L2-normalized prototype embeddings.
        crops: (N, 3, 224, 224) preprocessed crops.

    Returns:
        category_ids: (N,) int array of predicted category IDs.
        similarities: (N,) float array of max cosine similarities.
    """
    if len(crops) == 0:
        return np.array([], dtype=np.int64), np.array([], dtype=np.float32)

    input_name = session.get_inputs()[0].name

    # Process in batches
    all_embeddings = []
    for i in range(0, len(crops), BATCH_SIZE):
        batch = crops[i : i + BATCH_SIZE]
        outputs = session.run(None, {input_name: batch})
        all_embeddings.append(outputs[0])

    embeddings = np.concatenate(all_embeddings, axis=0)  # (N, 1280)

    # L2-normalize embeddings
    norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
    norms = np.maximum(norms, 1e-8)
    embeddings = embeddings / norms

    # Cosine similarity against gallery (gallery is already L2-normalized)
    similarities = embeddings @ gallery.T  # (N, num_categories)

    category_ids = similarities.argmax(axis=1)
    max_similarities = similarities.max(axis=1)

    return category_ids, max_similarities


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=str, required=True)
    parser.add_argument("--output", type=str, required=True)
    args = parser.parse_args()

    input_dir = Path(args.input)
    output_path = Path(args.output)
    start_time = time.time()

    # ── Load models ──────────────────────────────────────────────────────
    model = YOLO(str(YOLO_PATH), task="detect")

    classifier_session = ort.InferenceSession(
        str(CLASSIFIER_PATH),
        providers=["CUDAExecutionProvider", "CPUExecutionProvider"],
    )

    gallery = np.load(str(GALLERY_PATH))  # (356, 1280)
    # Ensure gallery is L2-normalized
    gallery_norms = np.linalg.norm(gallery, axis=1, keepdims=True)
    gallery_norms = np.maximum(gallery_norms, 1e-8)
    gallery = gallery / gallery_norms

    load_time = time.time() - start_time

    # ── Find all test images ─────────────────────────────────────────────
    image_paths = sorted(
        list(input_dir.glob("*.jpg")) + list(input_dir.glob("*.jpeg"))
    )
    n_images = len(image_paths)

    # Time budget: decide if TTA is feasible
    available_time = 300 - load_time - 10
    estimated_time_with_tta = n_images * 0.8  # slightly more with classifier
    use_tta = USE_TTA and estimated_time_with_tta < available_time

    predictions: list[dict] = []
    predict_kwargs = dict(
        imgsz=IMGSZ,
        conf=CONF_THRESHOLD,
        iou=IOU_THRESHOLD,
        max_det=MAX_DETECTIONS,
        verbose=False,
    )

    for img_path in image_paths:
        image_id = parse_image_id(img_path.name)
        img = cv2.imread(str(img_path))
        img_h, img_w = img.shape[:2]

        if use_tta:
            # ── Original pass ────────────────────────────────────────
            results_orig = model.predict(source=img, **predict_kwargs)
            boxes_orig, scores_orig, labels_orig, _, yolo_cats_orig = extract_detections(
                results_orig, img_w, img_h, flip_horizontal=False
            )

            # ── Flipped pass ─────────────────────────────────────────
            img_flipped = cv2.flip(img, 1)
            results_flip = model.predict(source=img_flipped, **predict_kwargs)
            boxes_flip, scores_flip, labels_flip, _, yolo_cats_flip = extract_detections(
                results_flip, img_w, img_h, flip_horizontal=True
            )

            # ── Merge with WBF ───────────────────────────────────────
            if boxes_orig or boxes_flip:
                all_boxes = [
                    boxes_orig if boxes_orig else [[0, 0, 0, 0]],
                    boxes_flip if boxes_flip else [[0, 0, 0, 0]],
                ]
                all_scores = [
                    scores_orig if scores_orig else [0],
                    scores_flip if scores_flip else [0],
                ]
                all_labels = [
                    labels_orig if labels_orig else [0],
                    labels_flip if labels_flip else [0],
                ]

                merged_boxes, merged_scores, merged_labels = weighted_boxes_fusion(
                    all_boxes, all_scores, all_labels,
                    iou_thr=0.5,
                    skip_box_thr=CONF_THRESHOLD,
                )

                det_boxes_pixel = []
                det_scores = []
                det_yolo_cats = []
                for box, score in zip(merged_boxes, merged_scores):
                    x1n, y1n, x2n, y2n = box
                    det_boxes_pixel.append([
                        x1n * img_w,
                        y1n * img_h,
                        x2n * img_w,
                        y2n * img_h,
                    ])
                    det_scores.append(float(score))
                    # After WBF merge, we don't have per-box YOLO categories
                    # Mark as needing embedding classification
                    det_yolo_cats.append(-1)
            else:
                det_boxes_pixel = []
                det_scores = []
                det_yolo_cats = []
        else:
            # ── Single pass (no TTA) ─────────────────────────────────
            results = model.predict(source=img, **predict_kwargs)
            _, scores_raw, _, boxes_pixel_raw, yolo_cats_raw = extract_detections(
                results, img_w, img_h, flip_horizontal=False
            )
            det_boxes_pixel = boxes_pixel_raw
            det_scores = scores_raw
            det_yolo_cats = yolo_cats_raw

        # ── Stage 2: Hybrid classification ───────────────────────────
        if not det_boxes_pixel:
            continue

        # Determine which detections need embedding classification
        needs_embedding = []
        for idx in range(len(det_boxes_pixel)):
            yolo_conf = det_scores[idx]
            yolo_cat = det_yolo_cats[idx]
            # Use embeddings if: TTA merged (cat=-1) or YOLO confidence is low
            if yolo_cat == -1 or yolo_conf < YOLO_CONF_THRESHOLD:
                needs_embedding.append(idx)

        # Run embedding classification only for uncertain detections
        emb_category_ids = np.full(len(det_boxes_pixel), -1, dtype=np.int64)
        emb_similarities = np.zeros(len(det_boxes_pixel), dtype=np.float32)

        if needs_embedding:
            emb_boxes = [det_boxes_pixel[i] for i in needs_embedding]
            crops = crop_and_preprocess(img, emb_boxes)
            cat_ids, sims = classify_crops(classifier_session, gallery, crops)
            for j, idx in enumerate(needs_embedding):
                emb_category_ids[idx] = cat_ids[j]
                emb_similarities[idx] = sims[j]

        # Build predictions using hybrid logic
        for idx in range(len(det_boxes_pixel)):
            x1, y1, x2, y2 = det_boxes_pixel[idx]
            yolo_conf = det_scores[idx]
            yolo_cat = det_yolo_cats[idx]

            if yolo_cat != -1 and yolo_conf >= YOLO_CONF_THRESHOLD:
                # Trust YOLO — high confidence on familiar product
                cat_id = yolo_cat
                score = yolo_conf
            else:
                # Use embedding classification
                cat_id = int(emb_category_ids[idx])
                sim = float(emb_similarities[idx])
                score = yolo_conf * (0.7 + 0.3 * sim)

            predictions.append({
                "image_id": image_id,
                "category_id": cat_id,
                "bbox": [
                    round(float(x1), 1),
                    round(float(y1), 1),
                    round(float(x2 - x1), 1),
                    round(float(y2 - y1), 1),
                ],
                "score": round(score, 4),
            })

    # ── Write output ─────────────────────────────────────────────────────
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(predictions))

    elapsed = time.time() - start_time
    print(
        f"Processed {n_images} images in {elapsed:.1f}s "
        f"({n_images / max(elapsed, 0.001):.1f} img/s), "
        f"TTA={'on' if use_tta else 'off'}, "
        f"{len(predictions)} predictions"
    )


if __name__ == "__main__":
    main()
