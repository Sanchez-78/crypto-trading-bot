"""Read-only Stonkfly readiness/observation diagnostics inside the root project."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.services.stonkfly.backend import NEURAL_FIELDS, memory_gib, preflight
from src.services.stonkfly.config import StonkflyConfig, UPSTREAM_COMMIT
from src.services.stonkfly.research import SignalSample, bucketed_summary, signal_diagnostics


def report(database: Path) -> dict:
    result = {"status": "NO_DATA", "execution_allowed": False, "readiness_eligible": False,
              "strategies": {}, "closed_hypothetical_trades": 0,
              "economic_verdict": "NOT_EVALUATED", "upstream_commit": UPSTREAM_COMMIT}
    if not database.is_file():
        return result
    with sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True) as connection:
        exists = connection.execute("SELECT 1 FROM sqlite_master WHERE name='shadow_strategy_predictions'").fetchone()
        if not exists:
            return result
        rows = connection.execute("SELECT decision_id,strategy_id,symbol,prediction_label,regime,"
                                  "observation_ms,exit_profile,metadata_json,stale FROM shadow_strategy_predictions "
                                  "ORDER BY observation_ms,decision_id")
        grouped = {}
        pairs = {}
        for decision, strategy, symbol, label, regime, timestamp, profile, metadata, stale in rows:
            features = json.loads(metadata)
            if strategy in ("stonkfly_frozen_paired_v1", "stonkfly_plastic_paired_v1"):
                fields = ("source_hash", "model_hash", "dataset_hash", "checkpoint_hash", "pair_sequence",
                          "input_sha256", "frame_profile", "experiment_protocol")
                if (all(key in features for key in fields)
                        and features["experiment_protocol"] == "paired_intrinsic_v1"):
                    key = (symbol, timestamp, *(features[field] for field in fields))
                    pairs.setdefault(key, []).append((strategy, label, bool(stale)))
            sample = SignalSample(
                observation_id=decision, strategy_id=strategy, symbol=symbol,
                observation_timestamp_ms=timestamp, input_sha256=features["input_sha256"], label=label,
                neural={key: features[key] for key in NEURAL_FIELDS if key in features},
                compute_seconds=features["compute_seconds"], signal_age_seconds=features["signal_age_seconds"],
                price_move_bps=features.get("price_move_during_inference_bps"), exit_profile=profile)
            entry = grouped.setdefault(strategy, {"samples": [], "stale_count": 0, "regimes": {}})
            entry["samples"].append(sample)
            entry["stale_count"] += int(stale)
            entry["regimes"][regime] = entry["regimes"].get(regime, 0) + 1
        for strategy, data in grouped.items():
            samples = data.pop("samples")
            result["strategies"][strategy] = {**data, "signals": signal_diagnostics(samples), "buckets": [
                bucketed_summary(samples, feature=key, cuts=cuts) for key, cuts in (
                    ("difference_hz", (-2, 0, 2)), ("gate_spikes", (1, 5, 20)),
                    ("compute_seconds", (1, 5, 10)), ("signal_age_seconds", (1, 5, 10)))
            ]}
        if grouped:
            result["status"] = "OBSERVATIONS_ONLY"
        if pairs:
            complete = [rows for rows in pairs.values() if len(rows) == 2
                        and {row[0] for row in rows} == {
                            "stonkfly_frozen_paired_v1", "stonkfly_plastic_paired_v1"}]
            result["paired_controls"] = {
                "protocol": "paired_intrinsic_v1", "complete_pairs": len(complete),
                "incomplete_or_ambiguous_pairs": len(pairs)-len(complete),
                "identical_label_pairs": sum(rows[0][1] == rows[1][1] for rows in complete),
                "stale_pairs": sum(any(row[2] for row in rows) for rows in complete),
                "reward_mode": "disabled", "economic_verdict": "NOT_EVALUATED",
                "readiness_eligible": False,
            }
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight", action="store_true")
    parser.add_argument("--benchmark", action="store_true", help="Finite real-model resource test on labelled offline controls")
    parser.add_argument("--observations", type=int, default=3)
    parser.add_argument("--db", type=Path, default=ROOT / "local_learning_storage/shadow_excursion.sqlite")
    args = parser.parse_args()
    if args.preflight and args.benchmark:
        parser.error("choose preflight or benchmark")
    if args.benchmark:
        from src.services.stonkfly.benchmark import benchmark
        data = benchmark(StonkflyConfig.from_env(), observations=args.observations)
    elif args.preflight:
        config = StonkflyConfig.from_env()
        try:
            total, available = memory_gib()
        except (ValueError, KeyError, OSError):
            total = available = None
        data = {"enabled": config.enabled, "mode": config.mode, "strategy_id": config.strategy_id,
                "resource_profile": config.resource_profile,
                "execution_allowed": False, "blockers": preflight(config),
                "memory_total_gib": total, "memory_available_gib": available,
                "minimum_total_memory_gib": config.minimum_total_memory_gib,
                "minimum_available_memory_gib": config.minimum_available_memory_gib,
                "worker_virtual_memory_limit_gib": config.worker_memory_limit_gib,
                "host_memory_reserve_gib": config.host_memory_reserve_gib,
                "upstream_commit": UPSTREAM_COMMIT}
    else:
        data = report(args.db)
    print(json.dumps(data, sort_keys=True, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
