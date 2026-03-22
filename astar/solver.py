"""A* Island solver — Bayesian prediction of Norse civilization simulation outcomes."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import requests

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

BASE_URL = "https://api.ainm.no/astar-island"
NUM_CLASSES = 6
PROB_FLOOR = 1e-4

# Terrain code → prediction class
TERRAIN_TO_CLASS = {0: 0, 10: 0, 11: 0, 1: 1, 2: 2, 3: 3, 4: 4, 5: 5}

# 3x3 tiling of 15x15 viewports to cover 40x40 map
VIEWPORT_POSITIONS = [
    (0, 0), (15, 0), (30, 0),
    (0, 15), (15, 15), (30, 15),
    (0, 30), (15, 30), (30, 30),
]

# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------


@dataclass
class CellFeatures:
    """Per-cell features derived from initial state."""

    terrain_code: int
    terrain_class: int
    dist_to_settlement: float
    is_coastal: bool
    adj_forest_count: int
    is_static: bool  # mountain or ocean — never changes


# ---------------------------------------------------------------------------
# Feature extraction
# ---------------------------------------------------------------------------


def compute_distance_map(grid: np.ndarray, settlements: list[dict]) -> np.ndarray:
    """Compute Manhattan distance from each cell to nearest settlement."""
    h, w = grid.shape
    dist = np.full((h, w), float("inf"))
    for s in settlements:
        sx, sy = s["x"], s["y"]
        for y in range(h):
            for x in range(w):
                d = abs(x - sx) + abs(y - sy)
                if d < dist[y, x]:
                    dist[y, x] = d
    return dist


def is_ocean(code: int) -> bool:
    return code == 10


def is_land(code: int) -> bool:
    return code not in (10, 5)  # not ocean, not mountain


def compute_coastal_map(grid: np.ndarray) -> np.ndarray:
    """A land cell is coastal if any of its 8 neighbors is ocean."""
    h, w = grid.shape
    coastal = np.zeros((h, w), dtype=bool)
    for y in range(h):
        for x in range(w):
            if not is_land(grid[y, x]):
                continue
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    if dy == 0 and dx == 0:
                        continue
                    ny, nx = y + dy, x + dx
                    if 0 <= ny < h and 0 <= nx < w and is_ocean(grid[ny, nx]):
                        coastal[y, x] = True
    return coastal


def compute_adj_forest_count(grid: np.ndarray) -> np.ndarray:
    """Count adjacent forest cells (8-connected) for each cell."""
    h, w = grid.shape
    adj = np.zeros((h, w), dtype=int)
    for y in range(h):
        for x in range(w):
            count = 0
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    if dy == 0 and dx == 0:
                        continue
                    ny, nx = y + dy, x + dx
                    if 0 <= ny < h and 0 <= nx < w and grid[ny, nx] == 4:
                        count += 1
            adj[y, x] = count
    return adj


def extract_features(grid: np.ndarray, settlements: list[dict]) -> np.ndarray:
    """Extract CellFeatures for every cell. Returns H x W structured array."""
    h, w = grid.shape
    dist_map = compute_distance_map(grid, settlements)
    coastal_map = compute_coastal_map(grid)
    forest_adj = compute_adj_forest_count(grid)

    features = np.empty((h, w), dtype=object)
    for y in range(h):
        for x in range(w):
            code = int(grid[y, x])
            cls = TERRAIN_TO_CLASS[code]
            static = code in (5, 10)  # mountain or ocean
            features[y, x] = CellFeatures(
                terrain_code=code,
                terrain_class=cls,
                dist_to_settlement=dist_map[y, x],
                is_coastal=bool(coastal_map[y, x]),
                adj_forest_count=int(forest_adj[y, x]),
                is_static=static,
            )
    return features


# ---------------------------------------------------------------------------
# Dirichlet prior model
# ---------------------------------------------------------------------------


ALPHA_SCALE = 10  # Prior strength: higher = trust prior more, ignore observations more

# Regime-specific calibrated priors from 134,000+ cells across 17 rounds.
# Indexed by regime -> (terrain_code, distance_bucket, is_coastal) -> [probs].
# Distance buckets: 0=d<=1, 1=d<=2, 2=d<=3, 3=d<=5, 4=d<=8, 5=d>8
# Regimes: "hostile" (<5% sett), "mild" (5-12%), "active" (12-20%), "thriving" (>20%)
REGIME_PRIORS: dict[str, dict[tuple[int, int, bool], list[float]]] = {}

# Fallback average priors (used when regime is unknown)
CALIBRATED_PRIORS: dict[tuple[int, int, bool], list[float]] = {}


def _dist_bucket(d: float) -> int:
    """Map distance to bucket index. 6 buckets for finer resolution."""
    if d <= 1: return 0
    if d <= 2: return 1
    if d <= 3: return 2
    if d <= 5: return 3
    if d <= 8: return 4
    return 5


def _build_calibrated_priors_from_analysis():
    """Build regime-specific and average priors from analysis ground truth data."""
    analysis_dir = Path(__file__).parent / "data" / "analysis"
    if not analysis_dir.exists():
        return

    avg_cells: dict[tuple, list] = {}
    regime_cells: dict[str, dict[tuple, list]] = {}

    for round_dir in sorted(analysis_dir.glob("round_*")):
        detail_path = round_dir / "round_detail.json"
        if not detail_path.exists():
            continue
        detail = json.loads(detail_path.read_text())

        for seed_idx in range(detail["seeds_count"]):
            gt_path = round_dir / f"ground_truth_seed_{seed_idx}.npy"
            if not gt_path.exists():
                continue
            gt = np.load(gt_path)
            grid = np.array(detail["initial_states"][seed_idx]["grid"])
            settlements = detail["initial_states"][seed_idx]["settlements"]
            features = extract_features(grid, settlements)

            # Determine regime for this seed
            non_static = ~np.isin(grid, [5, 10])
            sett_pct = gt[non_static][:, 1].mean() * 100
            regime = _classify_regime(sett_pct)

            if regime not in regime_cells:
                regime_cells[regime] = {}

            h, w = grid.shape
            for y in range(h):
                for x in range(w):
                    f = features[y, x]
                    if f.terrain_code in (5, 10):
                        continue
                    d = f.dist_to_settlement
                    d_bucket = _dist_bucket(d)
                    key = (f.terrain_code, d_bucket, f.is_coastal)

                    # Average priors
                    if key not in avg_cells:
                        avg_cells[key] = []
                    avg_cells[key].append(gt[y, x])

                    # Regime-specific priors
                    if key not in regime_cells[regime]:
                        regime_cells[regime][key] = []
                    regime_cells[regime][key].append(gt[y, x])

    for key, gts in avg_cells.items():
        CALIBRATED_PRIORS[key] = list(np.mean(gts, axis=0))

    for regime, groups in regime_cells.items():
        REGIME_PRIORS[regime] = {}
        for key, gts in groups.items():
            REGIME_PRIORS[regime][key] = list(np.mean(gts, axis=0))

    if CALIBRATED_PRIORS:
        n_cells = sum(len(v) for v in avg_cells.values())
        print(f"  Loaded calibrated priors: {len(CALIBRATED_PRIORS)} groups, "
              f"{len(REGIME_PRIORS)} regimes, {n_cells} cells")


def _classify_regime(settlement_pct: float) -> str:
    """Classify round regime based on settlement percentage of dynamic cells."""
    if settlement_pct < 5:
        return "hostile"
    if settlement_pct < 12:
        return "mild"
    if settlement_pct < 20:
        return "active"
    return "thriving"


def detect_regime(obs_counts: np.ndarray, features: np.ndarray) -> str:
    """Detect regime from observation counts.

    Counts what % of observed dynamic cells are settlements.
    Works reliably with just 1 observation per cell.
    """
    h, w = features.shape
    sett_obs = 0
    total_dynamic_obs = 0

    for y in range(h):
        for x in range(w):
            f = features[y, x]
            if f.is_static:
                continue
            n = obs_counts[y, x].sum()
            if n > 0:
                sett_obs += obs_counts[y, x, 1]  # class 1 = settlement
                total_dynamic_obs += n

    if total_dynamic_obs == 0:
        return "active"  # fallback

    sett_pct = sett_obs / total_dynamic_obs * 100
    regime = _classify_regime(sett_pct)
    return regime


def build_prior(features: np.ndarray, regime: str | None = None) -> np.ndarray:
    """Build Dirichlet alpha prior for each cell. Returns H x W x 6 array.

    If regime is provided, uses regime-specific calibrated priors.
    Otherwise uses average calibrated priors (fallback).
    """
    # Load calibrated priors on first call
    if not CALIBRATED_PRIORS:
        _build_calibrated_priors_from_analysis()

    h, w = features.shape
    alpha = np.full((h, w, NUM_CLASSES), PROB_FLOOR)

    for y in range(h):
        for x in range(w):
            f: CellFeatures = features[y, x]
            alpha[y, x] = _cell_prior(f, regime)

    return alpha


def _cell_prior(f: CellFeatures, regime: str | None = None) -> np.ndarray:
    """Return Dirichlet alpha vector for a single cell based on its features."""

    # --- Static cells: strong priors (same for all regimes) ---
    if f.terrain_code == 5:  # Mountain — never changes
        return np.array([0.01, 0.01, 0.01, 0.01, 0.01, 10.0])

    if f.terrain_code == 10:  # Ocean — never changes
        return np.array([10.0, 0.01, 0.01, 0.01, 0.01, 0.01])

    # --- Dynamic cells: use regime-specific or average calibrated priors ---
    d = f.dist_to_settlement
    d_bucket = _dist_bucket(d)
    key = (f.terrain_code, d_bucket, f.is_coastal)

    # Try regime-specific first
    probs = None
    if regime and regime in REGIME_PRIORS and key in REGIME_PRIORS[regime]:
        probs = np.array(REGIME_PRIORS[regime][key])
    elif key in CALIBRATED_PRIORS:
        probs = np.array(CALIBRATED_PRIORS[key])

    if probs is not None:
        alpha = np.maximum(probs * ALPHA_SCALE, 0.01)
        return alpha

    # --- Fallback: hand-tuned heuristics (only used if no analysis data) ---
    if f.terrain_code == 4:  # Forest
        if d > 5:
            return np.array([0.16, 0.42, 0.06, 0.04, 9.32, 0.01]) * (ALPHA_SCALE / 10)
        if d <= 2:
            return np.array([1.17, 2.11, 0.10, 0.19, 6.43, 0.01]) * (ALPHA_SCALE / 10)
        return np.array([0.62, 1.14, 0.08, 0.12, 8.04, 0.01]) * (ALPHA_SCALE / 10)

    if f.terrain_code in (1, 2):  # Settlement or Port
        if f.is_coastal:
            return np.array([4.54, 2.31, 0.74, 0.23, 2.18, 0.01]) * (ALPHA_SCALE / 10)
        return np.array([4.41, 3.22, 0.01, 0.26, 2.12, 0.01]) * (ALPHA_SCALE / 10)

    # Plains/Empty
    if f.is_coastal and d <= 3:
        return np.array([7.69, 1.00, 0.78, 0.14, 0.39, 0.01]) * (ALPHA_SCALE / 10)
    if d <= 1:
        return np.array([6.92, 2.17, 0.08, 0.19, 0.64, 0.01]) * (ALPHA_SCALE / 10)
    if d <= 3:
        return np.array([7.34, 1.90, 0.11, 0.17, 0.48, 0.01]) * (ALPHA_SCALE / 10)
    if d <= 6:
        return np.array([8.40, 1.11, 0.09, 0.11, 0.29, 0.01]) * (ALPHA_SCALE / 10)
    return np.array([9.41, 0.41, 0.06, 0.04, 0.07, 0.01]) * (ALPHA_SCALE / 10)


# ---------------------------------------------------------------------------
# API client
# ---------------------------------------------------------------------------


class AstarClient:
    """Thin wrapper around the A* Island API."""

    def __init__(self, token: str):
        self.session = requests.Session()
        self.session.headers["Authorization"] = f"Bearer {token}"

    def get_rounds(self) -> list[dict]:
        return self._get("/rounds")

    def get_active_round(self) -> dict | None:
        rounds = self.get_rounds()
        return next((r for r in rounds if r["status"] == "active"), None)

    def get_round_detail(self, round_id: str) -> dict:
        return self._get(f"/rounds/{round_id}")

    def get_budget(self) -> dict:
        return self._get("/budget")

    def simulate(
        self,
        round_id: str,
        seed_index: int,
        vx: int,
        vy: int,
        vw: int = 15,
        vh: int = 15,
    ) -> dict:
        return self._post(
            "/simulate",
            {
                "round_id": round_id,
                "seed_index": seed_index,
                "viewport_x": vx,
                "viewport_y": vy,
                "viewport_w": vw,
                "viewport_h": vh,
            },
        )

    def submit(self, round_id: str, seed_index: int, prediction: list) -> dict:
        return self._post(
            "/submit",
            {
                "round_id": round_id,
                "seed_index": seed_index,
                "prediction": prediction,
            },
        )

    def get_analysis(self, round_id: str, seed_index: int) -> dict:
        return self._get(f"/analysis/{round_id}/{seed_index}")

    def get_my_rounds(self) -> list[dict]:
        return self._get("/my-rounds")

    def get_leaderboard(self) -> list[dict]:
        return self._get("/leaderboard")

    # --- internals ---

    def _get(self, path: str):
        url = f"{BASE_URL}{path}"
        resp = self.session.get(url, timeout=30)
        resp.raise_for_status()
        return resp.json()

    def _post(self, path: str, data: dict, retries: int = 2):
        url = f"{BASE_URL}{path}"
        for attempt in range(retries + 1):
            resp = self.session.post(url, json=data, timeout=30)
            if resp.status_code == 429:
                if attempt < retries:
                    time.sleep(1)
                    continue
            resp.raise_for_status()
            return resp.json()
        return resp.json()  # unreachable but satisfies type checker


# ---------------------------------------------------------------------------
# Query engine
# ---------------------------------------------------------------------------


def run_queries(
    client: AstarClient,
    round_id: str,
    num_seeds: int,
    height: int,
    width: int,
    save_dir: Path,
) -> tuple[np.ndarray, list[list[list[dict]]]]:
    """Run simulation queries and collect observations.

    Every raw API response is saved to save_dir/queries/ immediately.
    Observation counts are saved after each query completes.

    Returns:
        obs_counts: (num_seeds, H, W, NUM_CLASSES) observation counts
        settlement_data: per-seed, per-query list of settlement dicts
    """
    query_dir = save_dir / "queries"
    query_dir.mkdir(exist_ok=True)

    obs_counts = np.zeros((num_seeds, height, width, NUM_CLASSES))
    settlement_data: list[list[list[dict]]] = [[] for _ in range(num_seeds)]

    budget = client.get_budget()
    remaining = budget.get("queries_max", 50) - budget.get("queries_used", 0)
    print(f"Budget: {remaining} queries remaining")

    query_num = 0

    # Full-map tiling: 9 queries per seed = 45 total
    for seed_idx in range(num_seeds):
        for vx, vy in VIEWPORT_POSITIONS:
            if remaining <= 0:
                print(f"  Budget exhausted at seed {seed_idx}")
                break

            time.sleep(0.2)  # respect 5 req/sec rate limit

            try:
                result = client.simulate(round_id, seed_idx, vx, vy)
            except requests.HTTPError as e:
                if e.response is not None and e.response.status_code == 429:
                    print(f"  Budget exhausted (429) at seed {seed_idx}")
                    remaining = 0
                    break
                print(f"  Query failed: {e}")
                continue

            # Save raw response immediately
            query_file = query_dir / f"query_{query_num:03d}_seed{seed_idx}_{vx}_{vy}.json"
            query_file.write_text(json.dumps(result, indent=2))
            query_num += 1

            vp = result["viewport"]
            grid = result["grid"]
            remaining = result.get("queries_max", 50) - result.get("queries_used", 0)

            # Count observations per class
            for dy in range(vp["h"]):
                for dx in range(vp["w"]):
                    code = grid[dy][dx]
                    cls = TERRAIN_TO_CLASS.get(code, 0)
                    obs_counts[seed_idx, vp["y"] + dy, vp["x"] + dx, cls] += 1

            # Store settlement metadata
            settlement_data[seed_idx].append(result.get("settlements", []))

            # Save observation counts after each query (crash-safe)
            np.save(save_dir / "obs_counts.npy", obs_counts)

            print(
                f"  Seed {seed_idx} viewport ({vx},{vy}) — "
                f"{len(result.get('settlements', []))} settlements, "
                f"{remaining} queries left"
            )

        if remaining <= 0:
            break

    # Final save of settlement data
    (save_dir / "settlement_data.json").write_text(json.dumps(settlement_data, indent=2))

    return obs_counts, settlement_data


# ---------------------------------------------------------------------------
# Prediction
# ---------------------------------------------------------------------------


def compute_predictions(
    alpha_prior: np.ndarray,
    obs_counts: np.ndarray,
    num_seeds: int,
) -> list[np.ndarray]:
    """Compute posterior mean predictions for each seed.

    Returns list of (H, W, NUM_CLASSES) arrays.
    """
    predictions = []
    for seed_idx in range(num_seeds):
        posterior = alpha_prior + obs_counts[seed_idx]
        pred = posterior / posterior.sum(axis=-1, keepdims=True)

        # Apply floor and renormalize
        pred = np.maximum(pred, PROB_FLOOR)
        pred = pred / pred.sum(axis=-1, keepdims=True)

        predictions.append(pred)
    return predictions


# ---------------------------------------------------------------------------
# Main pipeline
# ---------------------------------------------------------------------------


def run(token: str, round_id: str | None = None, dry_run: bool = False):
    """Execute the full solver pipeline.

    All data is saved to data/round_XX/ so nothing is lost:
      - round_detail.json — full API response with initial states
      - priors/seed_X.npy — Dirichlet alpha priors per seed
      - queries/ — every raw API response from simulation queries
      - obs_counts.npy — observation count matrix (updated after each query)
      - settlement_data.json — settlement metadata from all queries
      - predictions/seed_X.npy — final prediction tensors
    """
    client = AstarClient(token)

    # --- Step 1: Find active round ---
    if round_id:
        detail = client.get_round_detail(round_id)
    else:
        active = client.get_active_round()
        if not active:
            print("No active round found. Listing all rounds:")
            for r in client.get_rounds():
                print(f"  Round {r.get('round_number')}: {r['status']} (id={r['id']})")
            return
        round_id = active["id"]
        detail = client.get_round_detail(round_id)

    width = detail["map_width"]
    height = detail["map_height"]
    num_seeds = detail["seeds_count"]
    round_num = detail.get("round_number", 0)
    print(f"Round {round_num}: {width}x{height}, {num_seeds} seeds")

    # --- Create save directory ---
    save_dir = Path(__file__).parent / "data" / f"round_{round_num:02d}"
    save_dir.mkdir(parents=True, exist_ok=True)
    (save_dir / "priors").mkdir(exist_ok=True)
    (save_dir / "predictions").mkdir(exist_ok=True)

    # Save round detail
    (save_dir / "round_detail.json").write_text(json.dumps(detail, indent=2))
    print(f"Saving all data to: {save_dir}")

    # --- Step 2: Verify initial states ---
    initial_states = detail["initial_states"]
    grids_identical = all(
        s["grid"] == initial_states[0]["grid"] for s in initial_states[1:]
    )
    print(f"Initial grids identical across seeds: {grids_identical}")

    # --- Step 3: Extract features from initial state ---
    all_features = []
    all_priors = []
    for seed_idx, state in enumerate(initial_states):
        grid = np.array(state["grid"])
        settlements = state["settlements"]
        print(
            f"  Seed {seed_idx}: {len(settlements)} settlements, "
            f"grid shape {grid.shape}"
        )

        features = extract_features(grid, settlements)
        alpha_prior = build_prior(features)
        all_features.append(features)
        all_priors.append(alpha_prior)

        # Save prior
        np.save(save_dir / "priors" / f"seed_{seed_idx}.npy", alpha_prior)

    # Use first seed's prior if grids are identical, otherwise per-seed
    if grids_identical:
        alpha_prior = all_priors[0]
        print("Using shared prior across all seeds")
    else:
        print("WARNING: Grids differ between seeds — using per-seed priors")

    # --- Step 4: Print feature summary ---
    f0 = all_features[0]
    static_count = sum(1 for y in range(height) for x in range(width) if f0[y, x].is_static)
    dynamic_count = height * width - static_count
    print(f"  Static cells: {static_count}, Dynamic cells: {dynamic_count}")

    if dry_run:
        print("\n--- DRY RUN: skipping queries and submission ---")
        obs_counts = np.zeros((num_seeds, height, width, NUM_CLASSES))
        if grids_identical:
            predictions = compute_predictions(alpha_prior, obs_counts, num_seeds)
        else:
            predictions = []
            for si in range(num_seeds):
                p = compute_predictions(all_priors[si], obs_counts[si:si+1], 1)
                predictions.append(p[0])
        for seed_idx, pred in enumerate(predictions):
            print(f"  Seed {seed_idx} prediction shape: {pred.shape}, "
                  f"sum check: {pred.sum(axis=-1).min():.4f}-{pred.sum(axis=-1).max():.4f}")
        return

    # --- Step 5: Run queries ---
    print("\n--- Running queries ---")
    obs_counts, settlement_data = run_queries(
        client, round_id, num_seeds, height, width, save_dir
    )

    # Report observation coverage
    for seed_idx in range(num_seeds):
        observed = (obs_counts[seed_idx].sum(axis=-1) > 0).sum()
        total_obs = obs_counts[seed_idx].sum()
        print(f"  Seed {seed_idx}: {observed}/{height*width} cells observed, "
              f"{int(total_obs)} total observations")

    # --- Step 6: Detect regime and rebuild priors ---
    print("\n--- Detecting regime from observations ---")
    all_priors = []  # rebuild with regime-specific priors
    for seed_idx in range(num_seeds):
        state = detail["initial_states"][seed_idx]
        grid_arr = np.array(state["grid"])
        settlements = state["settlements"]
        feats = extract_features(grid_arr, settlements)

        regime = detect_regime(obs_counts[seed_idx], feats)
        print(f"  Seed {seed_idx}: regime = {regime}")

        regime_prior = build_prior(feats, regime=regime)
        all_priors.append(regime_prior)
        np.save(save_dir / "priors" / f"seed_{seed_idx}.npy", regime_prior)

    # --- Step 7: Compute predictions ---
    print("\n--- Computing predictions ---")
    predictions = []
    for seed_idx in range(num_seeds):
        pred_list = compute_predictions(
            all_priors[seed_idx],
            obs_counts[seed_idx:seed_idx+1],
            1,
        )
        predictions.append(pred_list[0])

    # Save predictions
    for seed_idx, pred in enumerate(predictions):
        np.save(save_dir / "predictions" / f"seed_{seed_idx}.npy", pred)
    print(f"  Predictions saved to {save_dir / 'predictions'}")

    # --- Step 7: Submit ---
    print("\n--- Submitting predictions ---")
    for seed_idx, pred in enumerate(predictions):
        # Validate
        sums = pred.sum(axis=-1)
        assert sums.min() > 0.99 and sums.max() < 1.01, (
            f"Seed {seed_idx}: probability sums out of range "
            f"[{sums.min():.4f}, {sums.max():.4f}]"
        )

        resp = client.submit(round_id, seed_idx, pred.tolist())
        print(f"  Seed {seed_idx}: {resp}")

    print(f"\nDone! All data saved to {save_dir}")
    print("You can re-run predictions from saved data without spending queries.")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def resubmit(token: str, round_dir: str):
    """Recompute and resubmit predictions from saved observation data.

    No queries are spent — uses saved obs_counts.npy.
    Rebuilds priors with regime detection from observations.
    """
    save_dir = Path(round_dir)
    if not save_dir.exists():
        print(f"ERROR: Directory {save_dir} does not exist")
        sys.exit(1)

    detail = json.loads((save_dir / "round_detail.json").read_text())
    round_id = detail["id"]
    width = detail["map_width"]
    height = detail["map_height"]
    num_seeds = detail["seeds_count"]
    round_num = detail.get("round_number", 0)

    print(f"Resubmitting round {round_num} from saved data in {save_dir}")

    obs_counts = np.load(save_dir / "obs_counts.npy")
    print(f"  Loaded obs_counts: {obs_counts.shape}")

    # Rebuild priors with regime detection
    predictions = []
    for seed_idx in range(num_seeds):
        state = detail["initial_states"][seed_idx]
        grid = np.array(state["grid"])
        settlements = state["settlements"]
        features = extract_features(grid, settlements)

        # Detect regime from observations
        regime = detect_regime(obs_counts[seed_idx], features)
        print(f"  Seed {seed_idx}: detected regime = {regime}")

        # Build regime-specific prior
        alpha_prior = build_prior(features, regime=regime)
        np.save(save_dir / "priors" / f"seed_{seed_idx}.npy", alpha_prior)

        # Compute prediction
        pred_list = compute_predictions(
            alpha_prior, obs_counts[seed_idx:seed_idx + 1], 1
        )
        predictions.append(pred_list[0])
        np.save(save_dir / "predictions" / f"seed_{seed_idx}.npy", pred_list[0])

    # Submit
    client = AstarClient(token)
    print("\n--- Submitting predictions ---")
    for seed_idx, pred in enumerate(predictions):
        sums = pred.sum(axis=-1)
        assert sums.min() > 0.99 and sums.max() < 1.01
        resp = client.submit(round_id, seed_idx, pred.tolist())
        print(f"  Seed {seed_idx}: {resp}")

    print("\nDone!")


def load_token() -> str:
    """Load token from --token arg, ASTAR_TOKEN env var, or .env file."""
    # Check env var first
    token = os.environ.get("ASTAR_TOKEN")
    if token:
        return token
    # Try .env file next to this script
    env_path = Path(__file__).parent / ".env"
    if env_path.exists():
        for line in env_path.read_text().strip().splitlines():
            if line.startswith("ASTAR_TOKEN="):
                return line.split("=", 1)[1].strip()
    return ""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="A* Island solver")
    parser.add_argument("--token", default=None, help="JWT auth token (or set ASTAR_TOKEN in .env)")
    parser.add_argument("--round-id", default=None, help="Round ID (auto-detect if omitted)")
    parser.add_argument("--dry-run", action="store_true", help="Skip queries and submission")
    parser.add_argument("--resubmit", default=None, help="Resubmit from saved data dir (e.g. data/round_17)")
    args = parser.parse_args()

    token = args.token or load_token()
    if not token:
        print("ERROR: No token. Pass --token or set ASTAR_TOKEN in .env")
        sys.exit(1)

    if args.resubmit:
        resubmit(token=token, round_dir=args.resubmit)
    else:
        run(token=token, round_id=args.round_id, dry_run=args.dry_run)
