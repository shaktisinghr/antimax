"""Normalization and fixed-denominator weighted scoring."""
from __future__ import annotations

from typing import Any

from .config import Benchmark, Config
from .sources.base import RawScore


class ScoringError(ValueError):
    pass


def normalize(value: float, bench: Benchmark) -> float:
    """Map a raw value to 0-100 using only explicit benchmark metadata."""
    if bench.scale == "fraction":
        lo, hi = 0.0, 1.0
    elif bench.scale == "percent":
        lo, hi = 0.0, 100.0
    else:
        lo, hi = bench.min, bench.max
    if not lo <= value <= hi:
        raise ScoringError(f"{bench.key}: value {value} outside [{lo}, {hi}]")
    if bench.direction == "lower_is_better":
        return 100 * (hi - value) / (hi - lo)
    return 100 * (value - lo) / (hi - lo)


def canonical_model_id(raw: RawScore, aliases: dict[str, str]) -> str:
    return aliases.get(raw.model_id) or f"{raw.source}:{raw.model_id}"


def score_run(cfg: Config, raws: list[RawScore]) -> dict[str, Any]:
    """Return per-use-case rankings and the per-benchmark observations behind them."""
    benches = {b.key: b for b in cfg.enabled_benchmarks()}
    observations: dict[tuple[str, str], dict[str, Any]] = {}
    for raw in raws:
        bench = benches.get(raw.benchmark_key)
        if bench is None:
            raise ScoringError(f"observation for disabled benchmark {raw.benchmark_key!r}")
        if bench.require_verified and raw.verification_status != "verified":
            continue
        model = canonical_model_id(raw, cfg.aliases)
        key = (model, bench.key)
        if key in observations:
            raise ScoringError(f"conflicting results for {model} on {bench.key}; add a reviewed alias or fix the source")
        observations[key] = {
            "benchmark": bench.key, "raw_value": raw.raw_value, "raw_unit": raw.raw_unit,
            "normalized": normalize(raw.raw_value, bench), "source": raw.source,
            "source_record_id": raw.source_record_id, "source_revision": raw.source_revision,
            "evaluation_date": raw.evaluation_date, "verification_status": raw.verification_status,
            "result_url": raw.result_url, "model_id_as_reported": raw.model_id,
        }

    models = sorted({m for m, _ in observations})
    result: dict[str, Any] = {}
    for uc_key in cfg.use_cases:
        ub = [b for b in benches.values() if b.use_case == uc_key]
        if not ub:
            continue
        rows = []
        for model in models:
            obs = [observations[(model, b.key)] for b in ub if (model, b.key) in observations]
            if not obs:
                continue
            by_key = {o["benchmark"]: o for o in obs}
            score = sum(
                b.weight * (by_key[b.key]["normalized"] if b.key in by_key else cfg.missing_score_penalty)
                for b in ub
            )
            coverage = sum(b.weight for b in ub if b.key in by_key)
            rows.append({
                "model": model,
                "score": round(score, 4),
                "weighted_coverage": round(coverage, 4),
                "eligible": coverage + 1e-9 >= cfg.minimum_weighted_coverage,
                "observed_count": len(obs),
                "missing": [b.key for b in ub if b.key not in by_key],
                "observations": obs,
            })
        # Eligible rows first, then score desc, coverage desc, canonical ID.
        rows.sort(key=lambda r: (not r["eligible"], -r["score"], -r["weighted_coverage"], r["model"]))
        result[uc_key] = rows
    return result
