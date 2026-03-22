"""
Build a gallery of category prototype embeddings for nearest-neighbor classification.

Outputs norgesgruppen/gallery.npy  shape (356, 1280)
"""

import json
import os
import time
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "norgesgruppen-data"
TRAIN_IMAGES = DATA / "train" / "images"
ANNOTATIONS = DATA / "train" / "annotations.json"
METADATA = DATA / "NM_NGD_product_images" / "metadata.json"
REF_DIR = DATA / "NM_NGD_product_images"
MODEL_PATH = ROOT / "norgesgruppen" / "classifier.onnx"
OUTPUT_PATH = ROOT / "norgesgruppen" / "gallery.npy"

NUM_CATEGORIES = 356
EMBED_DIM = 1280
BATCH_SIZE = 32
PAD_FRAC = 0.10

MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32).reshape(1, 1, 3)
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32).reshape(1, 1, 3)


def load_annotations():
    with open(ANNOTATIONS) as f:
        data = json.load(f)
    images = {img["id"]: img for img in data["images"]}
    categories = {cat["id"]: cat["name"] for cat in data["categories"]}
    return images, data["annotations"], categories


def load_metadata():
    with open(METADATA) as f:
        return json.load(f)


def crop_and_preprocess(img, bbox, img_w, img_h):
    """Crop with 10% padding, resize to 224x224, normalize."""
    x, y, w, h = bbox
    pad_x = w * PAD_FRAC
    pad_y = h * PAD_FRAC
    x1 = max(0, int(x - pad_x))
    y1 = max(0, int(y - pad_y))
    x2 = min(img_w, int(x + w + pad_x))
    y2 = min(img_h, int(y + h + pad_y))
    crop = img[y1:y2, x1:x2]
    if crop.size == 0:
        crop = img[int(y):int(y + h), int(x):int(x + w)]
    crop = cv2.resize(crop, (224, 224))
    crop = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)
    crop = crop.astype(np.float32) / 255.0
    crop = (crop - MEAN) / STD
    # HWC -> CHW
    crop = crop.transpose(2, 0, 1)
    return crop


def extract_embeddings(session, batch):
    """Run inference on a batch of preprocessed images (N,3,224,224)."""
    inp = np.stack(batch).astype(np.float32)
    out = session.run(None, {"input": inp})
    return out[0]  # (N, 1280)


def preprocess_image_file(path):
    """Load an image file, resize to 224x224, normalize, return CHW array."""
    img = cv2.imread(str(path))
    if img is None:
        return None
    img = cv2.resize(img, (224, 224))
    img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    img = img.astype(np.float32) / 255.0
    img = (img - MEAN) / STD
    return img.transpose(2, 0, 1)


def main():
    t0 = time.time()
    print("Loading annotations and metadata...")
    images, annotations, categories = load_annotations()
    metadata = load_metadata()

    # Build category_name -> category_id mapping
    cat_name_to_id = {name: cid for cid, name in categories.items()}

    # Build EAN -> category_id mapping from metadata
    ean_to_catid = {}
    for product in metadata["products"]:
        name = product["product_name"]
        ean = product["product_code"]
        if name in cat_name_to_id:
            ean_to_catid[ean] = cat_name_to_id[name]

    print(f"Mapped {len(ean_to_catid)} EANs to category IDs")

    # Group annotations by image_id for efficient loading
    anns_by_image = {}
    for ann in annotations:
        anns_by_image.setdefault(ann["image_id"], []).append(ann)

    # Collect per-category annotation indices, and hold out last crop for categories with >=2
    # We process annotations in their original order per category
    anns_by_cat = {}
    for ann in annotations:
        anns_by_cat.setdefault(ann["category_id"], []).append(ann)

    holdout_ann_ids = set()
    holdout_anns = {}  # cat_id -> annotation
    for cat_id, cat_anns in anns_by_cat.items():
        if len(cat_anns) >= 2:
            holdout = cat_anns[-1]
            holdout_ann_ids.add(holdout["id"])
            holdout_anns[cat_id] = holdout

    print(f"Hold-out set: {len(holdout_anns)} categories with >=2 crops")

    # Initialize ONNX session
    print("Loading ONNX model...")
    session = ort.InferenceSession(str(MODEL_PATH), providers=["CPUExecutionProvider"])

    # ---- Phase 1: Extract embeddings from training crops ----
    print("Extracting embeddings from training crops...")
    # We'll accumulate embeddings per category
    cat_embeddings = {cid: [] for cid in range(NUM_CATEGORIES)}
    holdout_embeddings = {}  # cat_id -> embedding

    batch = []
    batch_meta = []  # (cat_id, is_holdout)

    def flush_batch():
        if not batch:
            return
        embs = extract_embeddings(session, batch)
        for i, (cat_id, is_holdout) in enumerate(batch_meta):
            if is_holdout:
                holdout_embeddings[cat_id] = embs[i]
            else:
                cat_embeddings[cat_id].append(embs[i])
        batch.clear()
        batch_meta.clear()

    image_ids_sorted = sorted(anns_by_image.keys())
    processed = 0
    for img_id in image_ids_sorted:
        img_info = images[img_id]
        img_path = TRAIN_IMAGES / img_info["file_name"]
        img = cv2.imread(str(img_path))
        if img is None:
            print(f"  WARNING: Could not load {img_path}")
            continue
        img_h, img_w = img.shape[:2]

        for ann in anns_by_image[img_id]:
            crop = crop_and_preprocess(img, ann["bbox"], img_w, img_h)
            is_holdout = ann["id"] in holdout_ann_ids
            batch.append(crop)
            batch_meta.append((ann["category_id"], is_holdout))

            if len(batch) >= BATCH_SIZE:
                flush_batch()
                processed += len(batch_meta) if batch_meta else BATCH_SIZE

        processed = sum(len(v) for v in cat_embeddings.values()) + len(holdout_embeddings)
        if processed % 2000 < 200:
            print(f"  Processed ~{processed} crops...")

    flush_batch()

    total_train = sum(len(v) for v in cat_embeddings.values())
    print(f"Extracted {total_train} training embeddings + {len(holdout_embeddings)} holdouts")

    # ---- Phase 2: Compute mean prototypes from training crops ----
    print("Computing category prototypes from training crops...")
    prototypes = np.zeros((NUM_CATEGORIES, EMBED_DIM), dtype=np.float32)
    train_counts = np.zeros(NUM_CATEGORIES, dtype=np.int32)

    for cat_id in range(NUM_CATEGORIES):
        embs = cat_embeddings[cat_id]
        if embs:
            prototypes[cat_id] = np.mean(embs, axis=0)
            train_counts[cat_id] = len(embs)

    cats_with_crops = np.sum(train_counts > 0)
    print(f"Categories with training crops: {cats_with_crops}/{NUM_CATEGORIES}")

    # ---- Phase 3: Merge reference product embeddings ----
    print("Processing reference product images...")
    ref_count = 0
    ref_cats = 0

    for ean, cat_id in ean_to_catid.items():
        ean_dir = REF_DIR / ean
        if not ean_dir.is_dir():
            continue

        ref_batch = []
        for img_file in sorted(ean_dir.iterdir()):
            if img_file.suffix.lower() in (".jpg", ".jpeg", ".png"):
                preprocessed = preprocess_image_file(img_file)
                if preprocessed is not None:
                    ref_batch.append(preprocessed)

        if not ref_batch:
            continue

        # Extract embeddings in batches
        all_ref_embs = []
        for i in range(0, len(ref_batch), BATCH_SIZE):
            chunk = ref_batch[i:i + BATCH_SIZE]
            embs = extract_embeddings(session, chunk)
            all_ref_embs.append(embs)

        ref_embs = np.concatenate(all_ref_embs, axis=0)
        ref_mean = np.mean(ref_embs, axis=0)
        n_ref = len(ref_embs)

        # Weighted merge with training prototype
        n_train = train_counts[cat_id]
        if n_train > 0:
            total = n_train + n_ref
            prototypes[cat_id] = (prototypes[cat_id] * n_train + ref_mean * n_ref) / total
        else:
            prototypes[cat_id] = ref_mean

        ref_count += n_ref
        ref_cats += 1

    print(f"Merged {ref_count} reference images from {ref_cats} categories")

    # ---- Phase 4: L2-normalize all prototypes ----
    norms = np.linalg.norm(prototypes, axis=1, keepdims=True)
    norms = np.maximum(norms, 1e-8)  # avoid division by zero
    prototypes = prototypes / norms

    # ---- Phase 5: Save gallery ----
    np.save(str(OUTPUT_PATH), prototypes)
    file_size = os.path.getsize(OUTPUT_PATH)
    print(f"\nSaved gallery: {OUTPUT_PATH}")
    print(f"  Shape: {prototypes.shape}")
    print(f"  File size: {file_size / 1024:.1f} KB")

    # ---- Phase 6: Holdout sanity check ----
    print("\n--- Holdout Sanity Check ---")
    correct = 0
    total = 0

    for cat_id, emb in holdout_embeddings.items():
        # L2-normalize holdout embedding
        emb_norm = emb / max(np.linalg.norm(emb), 1e-8)
        # Cosine similarity (prototypes already L2-normed)
        sims = prototypes @ emb_norm
        pred = np.argmax(sims)
        if pred == cat_id:
            correct += 1
        total += 1

    accuracy = correct / total * 100 if total > 0 else 0
    print(f"Holdout accuracy: {correct}/{total} = {accuracy:.1f}%")

    # ---- Phase 7: Quality report ----
    print("\n--- Quality Report ---")
    cats_no_crops = NUM_CATEGORIES - int(cats_with_crops)
    print(f"Categories with training crops: {cats_with_crops}")
    print(f"Categories WITHOUT training crops: {cats_no_crops}")
    print(f"Categories with reference images: {ref_cats}")
    cats_without_ref = NUM_CATEGORIES - ref_cats
    print(f"Categories WITHOUT reference images: {cats_without_ref}")

    zero_norm_cats = np.sum(np.linalg.norm(prototypes, axis=1) < 0.5)
    if zero_norm_cats > 0:
        print(f"WARNING: {zero_norm_cats} categories have near-zero prototypes (no data)")

    elapsed = time.time() - t0
    print(f"\nTotal time: {elapsed:.1f}s")


if __name__ == "__main__":
    main()
