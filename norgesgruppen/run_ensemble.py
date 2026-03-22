"""Submission entry point — YOLO + RT-DETR ensemble.

Runs both models on each image, merges predictions with Weighted Boxes Fusion.
YOLO (convolutions) and RT-DETR (transformers) make different errors,
so ensembling typically gives +3-5% mAP.

YOLO loaded via ultralytics, RT-DETR loaded via onnxruntime directly
(ultralytics 8.1.0 RTDETR class rejects ONNX files).

Competition contract:
    python run.py --input /data/images --output /output/predictions.json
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

# Paths
ROOT = Path(__file__).parent
YOLO_PATH = ROOT / "best.onnx"
RTDETR_PATH = ROOT / "rtdetr.onnx"

# Detection settings
IMGSZ = 1280
CONF_THRESHOLD = 0.01
IOU_THRESHOLD = 0.7
MAX_DETECTIONS = 300
WBF_IOU_THR = 0.5


def parse_image_id(filename: str) -> int:
    match = re.search(r"(\d+)", filename)
    if match:
        return int(match.group(1))
    raise ValueError(f"Cannot extract image_id from {filename}")


def extract_yolo_detections(results, img_w: int, img_h: int):
    """Extract normalized boxes, scores, labels from YOLO ultralytics results."""
    boxes_norm, scores, labels = [], [], []
    for result in results:
        for i in range(len(result.boxes)):
            x1, y1, x2, y2 = result.boxes.xyxy[i].cpu().tolist()
            x1n = max(0.0, min(1.0, x1 / img_w))
            y1n = max(0.0, min(1.0, y1 / img_h))
            x2n = max(0.0, min(1.0, x2 / img_w))
            y2n = max(0.0, min(1.0, y2 / img_h))
            if x2n <= x1n or y2n <= y1n:
                continue
            boxes_norm.append([x1n, y1n, x2n, y2n])
            scores.append(float(result.boxes.conf[i].item()))
            labels.append(int(result.boxes.cls[i].item()))
    return boxes_norm, scores, labels


def preprocess_rtdetr(img_bgr: np.ndarray, imgsz: int = 1280) -> np.ndarray:
    """Preprocess image for RT-DETR ONNX: resize, normalize, CHW, batch."""
    img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
    img_resized = cv2.resize(img_rgb, (imgsz, imgsz))
    img_float = img_resized.astype(np.float32) / 255.0
    # RT-DETR uses ImageNet normalization
    mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
    std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
    img_norm = (img_float - mean) / std
    img_chw = img_norm.transpose(2, 0, 1)  # HWC -> CHW
    return np.expand_dims(img_chw, axis=0)  # add batch dim


def extract_rtdetr_detections(
    session: ort.InferenceSession,
    img_bgr: np.ndarray,
    img_w: int,
    img_h: int,
    conf_thr: float = 0.01,
) -> tuple[list, list, list]:
    """Run RT-DETR ONNX and extract detections.

    RT-DETR ONNX output: (batch, 300, 4+nc) where 4 = xywh normalized, nc = class scores.
    No NMS needed — RT-DETR uses bipartite matching, outputs are already deduplicated.
    """
    input_tensor = preprocess_rtdetr(img_bgr, IMGSZ)
    input_name = session.get_inputs()[0].name
    outputs = session.run(None, {input_name: input_tensor})
    preds = outputs[0][0]  # (300, 4+nc)

    nc = preds.shape[1] - 4
    boxes_xywh = preds[:, :4]     # (300, 4) — normalized xywh
    class_scores = preds[:, 4:]   # (300, nc)

    boxes_norm, scores, labels = [], [], []

    for i in range(len(preds)):
        max_score = float(np.max(class_scores[i]))
        if max_score < conf_thr:
            continue

        cls_id = int(np.argmax(class_scores[i]))
        cx, cy, w, h = boxes_xywh[i]

        # Convert xywh center to xyxy normalized
        x1 = max(0.0, min(1.0, float(cx - w / 2)))
        y1 = max(0.0, min(1.0, float(cy - h / 2)))
        x2 = max(0.0, min(1.0, float(cx + w / 2)))
        y2 = max(0.0, min(1.0, float(cy + h / 2)))

        if x2 <= x1 or y2 <= y1:
            continue

        boxes_norm.append([x1, y1, x2, y2])
        scores.append(max_score)
        labels.append(cls_id)

    return boxes_norm, scores, labels


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=str, required=True)
    parser.add_argument("--output", type=str, required=True)
    args = parser.parse_args()

    input_dir = Path(args.input)
    output_path = Path(args.output)
    start_time = time.time()

    # Load YOLO via ultralytics
    yolo = YOLO(str(YOLO_PATH), task="detect")

    # Load RT-DETR via onnxruntime directly
    rtdetr = ort.InferenceSession(
        str(RTDETR_PATH),
        providers=["CUDAExecutionProvider", "CPUExecutionProvider"],
    )

    load_time = time.time() - start_time

    # Find all test images
    image_paths = sorted(
        list(input_dir.glob("*.jpg")) + list(input_dir.glob("*.jpeg"))
    )
    n_images = len(image_paths)

    predict_kwargs = dict(
        imgsz=IMGSZ, conf=CONF_THRESHOLD, iou=IOU_THRESHOLD,
        max_det=MAX_DETECTIONS, verbose=False,
    )

    predictions: list[dict] = []

    for img_path in image_paths:
        image_id = parse_image_id(img_path.name)
        img = cv2.imread(str(img_path))
        if img is None:
            continue
        img_h, img_w = img.shape[:2]

        # Run YOLO
        results_yolo = yolo.predict(source=img, **predict_kwargs)
        boxes_yolo, scores_yolo, labels_yolo = extract_yolo_detections(
            results_yolo, img_w, img_h
        )

        # Run RT-DETR
        boxes_rtdetr, scores_rtdetr, labels_rtdetr = extract_rtdetr_detections(
            rtdetr, img, img_w, img_h, conf_thr=CONF_THRESHOLD
        )

        # Single-class WBF merge (labels=0 for all, pick winning class after)
        # This avoids WBF creating duplicates when models disagree on class
        if boxes_yolo or boxes_rtdetr:
            all_boxes = [
                boxes_yolo if boxes_yolo else [[0, 0, 0, 0]],
                boxes_rtdetr if boxes_rtdetr else [[0, 0, 0, 0]],
            ]
            all_scores = [
                scores_yolo if scores_yolo else [0],
                scores_rtdetr if scores_rtdetr else [0],
            ]
            # Use zeros for single-class merging
            all_labels = [
                [0] * len(scores_yolo) if scores_yolo else [0],
                [0] * len(scores_rtdetr) if scores_rtdetr else [0],
            ]

            merged_boxes, merged_scores, _ = weighted_boxes_fusion(
                all_boxes, all_scores, all_labels,
                iou_thr=WBF_IOU_THR,
                skip_box_thr=CONF_THRESHOLD,
            )

            # For each merged box, find which original prediction is closest
            # and use that model's class label
            yolo_boxes_arr = np.array(boxes_yolo) if boxes_yolo else np.empty((0, 4))
            yolo_labels_arr = np.array(labels_yolo) if labels_yolo else np.empty(0)
            yolo_scores_arr = np.array(scores_yolo) if scores_yolo else np.empty(0)
            rtdetr_boxes_arr = np.array(boxes_rtdetr) if boxes_rtdetr else np.empty((0, 4))
            rtdetr_labels_arr = np.array(labels_rtdetr) if labels_rtdetr else np.empty(0)
            rtdetr_scores_arr = np.array(scores_rtdetr) if scores_rtdetr else np.empty(0)

            for box, score in zip(merged_boxes, merged_scores):
                # Find best matching original box by IoU
                best_label = 0
                best_conf = 0.0

                for orig_boxes, orig_labels, orig_scores in [
                    (yolo_boxes_arr, yolo_labels_arr, yolo_scores_arr),
                    (rtdetr_boxes_arr, rtdetr_labels_arr, rtdetr_scores_arr),
                ]:
                    if len(orig_boxes) == 0:
                        continue
                    # Compute IoU between merged box and all original boxes
                    x1 = np.maximum(box[0], orig_boxes[:, 0])
                    y1 = np.maximum(box[1], orig_boxes[:, 1])
                    x2 = np.minimum(box[2], orig_boxes[:, 2])
                    y2 = np.minimum(box[3], orig_boxes[:, 3])
                    intersection = np.maximum(0, x2 - x1) * np.maximum(0, y2 - y1)
                    box_area = (box[2] - box[0]) * (box[3] - box[1])
                    orig_areas = (orig_boxes[:, 2] - orig_boxes[:, 0]) * (orig_boxes[:, 3] - orig_boxes[:, 1])
                    union = box_area + orig_areas - intersection
                    ious = intersection / np.maximum(union, 1e-8)

                    best_idx = np.argmax(ious)
                    if orig_scores[best_idx] > best_conf:
                        best_conf = float(orig_scores[best_idx])
                        best_label = int(orig_labels[best_idx])

                x1, y1, x2, y2 = box
                predictions.append({
                    "image_id": image_id,
                    "category_id": best_label,
                    "bbox": [
                        round(x1 * img_w, 1),
                        round(y1 * img_h, 1),
                        round((x2 - x1) * img_w, 1),
                        round((y2 - y1) * img_h, 1),
                    ],
                    "score": round(float(score), 4),
                })

    # Write output
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(predictions))

    elapsed = time.time() - start_time
    print(f"Processed {n_images} images in {elapsed:.1f}s "
          f"({n_images / max(elapsed, 0.001):.1f} img/s), "
          f"{len(predictions)} predictions")


if __name__ == "__main__":
    main()
