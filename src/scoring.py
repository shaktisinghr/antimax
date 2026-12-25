"""Normalization, freshness filtering, long-tail pruning, and fixed-denominator weighted scoring."""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass
from typing import Any

from .config import Benchmark, Config
from .models import is_rolling_alias, model_key
from .sources.base import RawScore

# Bump when normalization, category scoring, eligibility or tie-breaking changes; it marks a
# version break in the published history.
METHOD_VERSION = "1"
_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


class ScoringError(ValueError):
    pass


def normalize(value: float, bench: Benchmark, bounds: tuple[float, float] | None = None) -> float:
    """Map a raw value to 0-100 using explicit benchmark metadata (or snapshot bounds for 'relative')."""
    if bench.scale == "fraction":
        lo, hi = 0.0, 1.0
    elif bench.scale == "percent":
        lo, hi = 0.0, 100.0
    elif bench.scale == "relative":
        if bounds is None or bounds[1] <= bounds[0]:
            raise ScoringError(f"{bench.key}: relative scale needs at least two distinct values")
        lo, hi = bounds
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


def normalization_rule_id(bench: Benchmark, bounds: tuple[float, float] | None = None) -> str:
    if bench.scale == "bounded":
        return f"bounded[{bench.min:g},{bench.max:g}]/{bench.direction}"
    if bench.scale == "relative" and bounds:
        return f"relative[{bounds[0]:g},{bounds[1]:g}]/{bench.direction}"
    return f"{bench.scale}/{bench.direction}"


def describe_transform(bench: Benchmark) -> str:
    if bench.scale == "relative":
        return ("score = 100 * (value - snapshot min) / (snapshot max - snapshot min); min and max are "
                "taken over every in-scope row of the pinned leaderboard snapshot, so the score is "
                f"relative to that field of models; {bench.direction}")
    lo, hi = {"fraction": (0.0, 1.0), "percent": (0.0, 100.0)}.get(bench.scale, (bench.min, bench.max))
    expr = f"(value - {lo:g}) / ({hi:g} - {lo:g})" if bench.direction == "higher_is_better" \
        else f"({hi:g} - value) / ({hi:g} - {lo:g})"
    return (f"score = 100 * {expr}; raw unit {bench.scale} in [{lo:g}, {hi:g}], {bench.direction}; "
            "out-of-range values fail the run")


def normalize_raw(raw: RawScore, bench: Benchmark, model: str,
                  bounds: tuple[float, float] | None = None) -> NormalizedScore:
    return NormalizedScore(
        raw_score_ref=f"{raw.source}:{raw.source_record_id}@{raw.source_revision}",
        canonical_model_id=model,
        normalized_score_0_to_100=normalize(raw.raw_value, bench, bounds),
        normalization_rule_id=normalization_rule_id(bench, bounds),
    )


def canonical_model_id(raw: RawScore, aliases: dict[str, str], matching: str = "exact") -> str:
    if raw.model_id in aliases:
        return aliases[raw.model_id]
    if matching == "normalized":
        key = model_key(raw.model_id)
        return aliases.get(key, key)
    return f"{raw.source}:{raw.model_id}"


def _parse_iso_date(value: str | None) -> dt.date | None:
    if not isinstance(value, str):
        return None
    m = _ISO_DATE.match(value.strip())
    if not m:
        return None
    try:
        return dt.date.fromisoformat(m.group(0))
    except ValueError:
        return None


def _is_stale(evaluation_date: str | None, cutoff: dt.date | None) -> bool:
    if cutoff is None:
        return False
    obs_date = _parse_iso_date(evaluation_date)
    return obs_date is not None and obs_date < cutoff


def _rank(models: list[str], observations: dict[tuple[str, str], dict[str, Any]],
          weighted: list[tuple[str, float]], cfg: Config) -> list[dict[str, Any]]:
    multi = len(weighted) >= 2
    min_obs = min(cfg.min_watchlist_benchmarks, len(weighted)) if multi else 1
    rows = []
    for model in models:
        obs = [observations[(model, k)] for k, _ in weighted if (model, k) in observations]
        if not obs:
            continue
        by_key = {o["benchmark"]: o for o in obs}
        score = sum(w * (by_key[k]["normalized"] if k in by_key else cfg.missing_score_penalty) for k, w in weighted)
        coverage = sum(w for k, w in weighted if k in by_key)
        eligible = (coverage + 1e-9 >= cfg.minimum_weighted_coverage) and (len(obs) >= min_obs)
        if multi and not eligible and len(obs) < cfg.min_watchlist_benchmarks:
            continue
        rows.append({
            "model": model,
            "score": round(score, 4),
            "weighted_coverage": round(coverage, 4),
            "eligible": eligible,
            "observed_count": len(obs),
            "missing": [k for k, _ in weighted if k not in by_key],
            "observations": obs,
        })
    # Eligible rows first, then score desc, coverage desc, canonical ID.
    rows.sort(key=lambda r: (not r["eligible"], -r["score"], -r["weighted_coverage"], r["model"]))
    return rows


def _collect_observations(
    cfg: Config, raws: list[RawScore], now: dt.datetime | None = None
) -> dict[tuple[str, str], dict[str, Any]]:
    benches = {b.key: b for b in cfg.enabled_benchmarks()}
    cutoff = (now.date() - dt.timedelta(days=cfg.retention_days)) if now is not None else None
    accepted: list[RawScore] = []
    for raw in raws:
        bench = benches.get(raw.benchmark_key)
        if bench is None:
            raise ScoringError(f"observation for disabled benchmark {raw.benchmark_key!r}")
        if bench.require_verified and raw.verification_status != "verified":
            continue
        if _is_stale(raw.evaluation_date, cutoff):
            continue
        if (cfg.model_matching == "normalized"
                and raw.model_id not in cfg.aliases
                and is_rolling_alias(raw.model_id)):
            continue
        accepted.append(raw)
    bounds: dict[str, tuple[float, float]] = {}
    for raw in accepted:
        lo, hi = bounds.get(raw.benchmark_key, (raw.raw_value, raw.raw_value))
        bounds[raw.benchmark_key] = (min(lo, raw.raw_value), max(hi, raw.raw_value))
    observations: dict[tuple[str, str], dict[str, Any]] = {}
    for raw in accepted:
        bench = benches[raw.benchmark_key]
        model = canonical_model_id(raw, cfg.aliases, cfg.model_matching)
        key = (model, bench.key)
        norm = normalize_raw(raw, bench, model, bounds.get(bench.key) if bench.scale == "relative" else None)
        if key in observations:
            if cfg.model_matching != "normalized":
                raise ScoringError(f"conflicting results for {model} on {bench.key}; add a reviewed alias or fix the source")
            # Reasoning-effort/snapshot variants of one model: keep the best reported configuration.
            prev = observations[key]
            prev["variants_considered"] += 1
            if (-norm.normalized_score_0_to_100, raw.model_id) >= (-prev["normalized"], prev["model_id_as_reported"]):
                continue
            considered = prev["variants_considered"]
        else:
            considered = 1
        observations[key] = {
            "benchmark": bench.key, "raw_value": raw.raw_value, "raw_unit": raw.raw_unit,
            "normalized": norm.normalized_score_0_to_100,
            "normalization_rule_id": norm.normalization_rule_id,
            "raw_score_ref": norm.raw_score_ref, "source": raw.source,
            "source_record_id": raw.source_record_id, "source_revision": raw.source_revision,
            "evaluation_date": raw.evaluation_date, "verification_status": raw.verification_status,
            "result_url": raw.result_url, "model_id_as_reported": raw.model_id,
            "variants_considered": considered,
        }
    return observations


def score_all(
    cfg: Config, raws: list[RawScore], now: dt.datetime | None = None
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, dict[str, list[dict[str, Any]]]]]:
    """Compute both combined use-case boards and per-subcategory boards from accepted observations.

    Evaluating subcategory boards directly from accepted observations ensures models observed in a
    single-benchmark subcategory (for example 3D assets inside Visual) remain eligible on their
    subcategory board even when pruned from the multi-benchmark combined board.
    """
    benches = {b.key: b for b in cfg.enabled_benchmarks()}
    observations = _collect_observations(cfg, raws, now=now)
    models = sorted({m for m, _ in observations})
    result: dict[str, list[dict[str, Any]]] = {}
    sub_result: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for uc_key in cfg.use_cases:
        ub = [b for b in benches.values() if b.use_case == uc_key]
        if not ub:
            continue
        result[uc_key] = _rank(models, observations, [(b.key, b.weight) for b in ub], cfg)
        subs = [s for s in (cfg.use_cases[uc_key].get("subcategories") or {})
                if any(b.subcategory == s for b in ub)]
        if len(subs) >= 2:
            sub_result[uc_key] = {}
            for sub in subs:
                sb = [b for b in ub if b.subcategory == sub]
                total = sum(b.weight for b in sb)
                sub_result[uc_key][sub] = _rank(models, observations, [(b.key, b.weight / total) for b in sb], cfg)
    return result, sub_result


def score_run(cfg: Config, raws: list[RawScore], now: dt.datetime | None = None) -> dict[str, Any]:
    """Return per-use-case rankings and the per-benchmark observations behind them."""
    return score_all(cfg, raws, now=now)[0]


def subcategory_scores(cfg: Config, scores: dict[str, Any]) -> dict[str, dict[str, list[dict[str, Any]]]]:
    """Per-subcategory boards derived from the combined rows, with weights rescaled to sum to 1."""
    out: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for uc_key, rows in scores.items():
        ub = cfg.enabled_benchmarks(uc_key)
        subs = [s for s in (cfg.use_cases[uc_key].get("subcategories") or {}) if any(b.subcategory == s for b in ub)]
        if len(subs) < 2:
            continue
        observations = {(r["model"], o["benchmark"]): o for r in rows for o in r["observations"]}
        models = [r["model"] for r in rows]
        out[uc_key] = {}
        for sub in subs:
            sb = [b for b in ub if b.subcategory == sub]
            total = sum(b.weight for b in sb)
            out[uc_key][sub] = _rank(models, observations, [(b.key, b.weight / total) for b in sb], cfg)
    return out
