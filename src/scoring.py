"""Normalization and fixed-denominator weighted scoring."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .config import Benchmark, Config
from .sources.base import RawScore


# Bump when normalization, category scoring, eligibility or tie-breaking changes; it marks a
# version break in the published history.
METHOD_VERSION = "1"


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


@dataclass(frozen=True)
class NormalizedScore:
    """Normalized observation; the raw value stays on the referenced RawScore."""
    raw_score_ref: str
    canonical_model_id: str
    normalized_score_0_to_100: float
    normalization_rule_id: str


def normalization_rule_id(bench: Benchmark) -> str:
    bounds = f"[{bench.min:g},{bench.max:g}]" if bench.scale == "bounded" else ""
    return f"{bench.scale}{bounds}/{bench.direction}"


def describe_transform(bench: Benchmark) -> str:
    lo, hi = {"fraction": (0.0, 1.0), "percent": (0.0, 100.0)}.get(bench.scale, (bench.min, bench.max))
    expr = f"(value - {lo:g}) / ({hi:g} - {lo:g})" if bench.direction == "higher_is_better" \
        else f"({hi:g} - value) / ({hi:g} - {lo:g})"
    return (f"score = 100 * {expr}; raw unit {bench.scale} in [{lo:g}, {hi:g}], {bench.direction}; "
            "out-of-range values fail the run")


def normalize_raw(raw: RawScore, bench: Benchmark, model: str) -> NormalizedScore:
    return NormalizedScore(
        raw_score_ref=f"{raw.source}:{raw.source_record_id}@{raw.source_revision}",
        canonical_model_id=model,
        normalized_score_0_to_100=normalize(raw.raw_value, bench),
        normalization_rule_id=normalization_rule_id(bench),
    )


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
        norm = normalize_raw(raw, bench, model)
        observations[key] = {
            "benchmark": bench.key, "raw_value": raw.raw_value, "raw_unit": raw.raw_unit,
            "normalized": norm.normalized_score_0_to_100,
            "normalization_rule_id": norm.normalization_rule_id,
            "raw_score_ref": norm.raw_score_ref, "source": raw.source,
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
