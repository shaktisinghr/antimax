"""Date-stamped history snapshots, 730-day rolling retention, and version-break detection.

While `system.release_stage` is `alpha` every record stays in epoch 1 with no version breaks;
definitions are still stored so tracking can start cleanly once the stage is set to `stable`
(the alpha -> stable switch itself is recorded as the first version break).

Each run yields one compact immutable record (`data/history/<run_id>.json`) storing only eligible
model scores and the scoring-relevant definitions used to compute them. When definitions differ
from the previous retained record the run starts a new comparability epoch and is marked as a
version break, so trends are never implied across a change in benchmark, protocol, weights,
penalty, threshold, aliases, cutoff, or formula.

Retention: records older than `system.retention_days` (default 730 days) are pruned on refresh
and removed from the repository to prevent bloat. A run ID collision fails the run.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path
from typing import Any

from .config import Config, DEFAULT_MIN_WATCHLIST_BENCHMARKS, DEFAULT_RETENTION_DAYS
from .scoring import METHOD_VERSION

BENCH_FIELDS = (
    "enabled", "source", "dataset_id", "task_id", "metric", "weight", "scale", "direction",
    "min", "max", "protocol", "require_verified", "deprecated", "replaced_by",
    "repo", "path", "model_field", "value_field", "date_field", "subcategory", "repo_type",
    "rows_field", "row_filter", "license", "archive_member",
)

_SYSTEM_DEFAULTS = {
    "model_matching": "exact",
    "retention_days": DEFAULT_RETENTION_DAYS,
    "min_watchlist_benchmarks": DEFAULT_MIN_WATCHLIST_BENCHMARKS,
    "release_stage": "stable",
}


class HistoryError(ValueError):
    pass


def _plain(value: Any) -> Any:
    # Stored definitions are compared with ones reloaded from JSON, so use JSON-native shapes.
    return dict(value) if isinstance(value, tuple) else value


def definitions(cfg: Config) -> dict[str, Any]:
    aliases = json.dumps(sorted(cfg.aliases.items()))
    return {
        "method_version": METHOD_VERSION,
        "missing_score_penalty": cfg.missing_score_penalty,
        "minimum_weighted_coverage": cfg.minimum_weighted_coverage,
        "model_matching": cfg.model_matching,
        "retention_days": cfg.retention_days,
        "min_watchlist_benchmarks": cfg.min_watchlist_benchmarks,
        "release_stage": cfg.release_stage,
        "aliases_hash": hashlib.sha256(aliases.encode()).hexdigest(),
        "aliases": dict(sorted(cfg.aliases.items())),
        "benchmarks": {
            b.key: {"use_case": b.use_case, **{f: _plain(getattr(b, f)) for f in BENCH_FIELDS}}
            for b in cfg.benchmarks.values() if b.enabled
        },
    }


def diff(prev: dict[str, Any], cur: dict[str, Any]) -> list[str]:
    """Human-readable reasons the two definition sets are not comparable."""
    out: list[str] = []
    for field in ("method_version", "missing_score_penalty", "minimum_weighted_coverage",
                  "model_matching", "retention_days", "min_watchlist_benchmarks", "release_stage"):
        prev_val = prev.get(field, _SYSTEM_DEFAULTS.get(field))
        if prev_val != cur[field]:
            out.append(f"{field} changed: {prev_val!r} -> {cur[field]!r}")
    if prev.get("aliases_hash") != cur["aliases_hash"]:
        old, new = prev.get("aliases", {}), cur["aliases"]
        added = sorted(set(new) - set(old))
        removed = sorted(set(old) - set(new))
        remapped = sorted(k for k in set(old) & set(new) if old[k] != new[k])
        out.append(f"model aliases changed (added {added}, removed {removed}, remapped {remapped})")
    pb, cb = prev.get("benchmarks", {}), cur["benchmarks"]
    for key in sorted(set(cb) - set(pb)):
        out.append(f"benchmark added: {key}")
    for key in sorted(set(pb) - set(cb)):
        out.append(f"benchmark removed: {key}")
    for key in sorted(set(pb) & set(cb)):
        for f in sorted(set(pb[key]) | set(cb[key])):
            if pb[key].get(f) != cb[key].get(f):
                out.append(f"benchmark {key}: {f} changed {pb[key].get(f)!r} -> {cb[key].get(f)!r}")
    return out


def _record_timestamp(rec: dict[str, Any]) -> dt.datetime | None:
    for key, fmt in (("generated_at", "%Y-%m-%dT%H:%M:%SZ"), ("run_id", "%Y%m%dT%H%M%SZ")):
        val = rec.get(key)
        if not isinstance(val, str):
            continue
        try:
            return dt.datetime.strptime(val, fmt).replace(tzinfo=dt.timezone.utc)
        except ValueError:
            pass
    return None


def prune(records: list[dict[str, Any]], now: dt.datetime, retention_days: int) -> list[dict[str, Any]]:
    """Drop history records strictly older than `now - retention_days`."""
    cutoff = now.astimezone(dt.timezone.utc) - dt.timedelta(days=retention_days)
    kept: list[dict[str, Any]] = []
    for rec in records:
        ts = _record_timestamp(rec)
        if ts is None or ts >= cutoff:
            kept.append(rec)
    return kept


def load(history_dir: str | Path | None) -> list[dict[str, Any]]:
    """Prior records, oldest first. A corrupt record fails closed rather than being skipped."""
    if not history_dir or not Path(history_dir).is_dir():
        return []
    records = []
    for path in sorted(Path(history_dir).glob("*.json")):
        try:
            rec = json.loads(path.read_text(encoding="utf-8"))
            if rec["run_id"] != path.stem or not isinstance(rec["epoch"], int):
                raise ValueError("run_id/epoch mismatch")
            rec["definitions"], rec["scores"]  # noqa: B018 - required keys
        except (OSError, ValueError, KeyError, TypeError) as e:
            raise HistoryError(f"invalid history record {path.name}: {e}") from e
        records.append(rec)
    return records


def build_record(
    cfg: Config, scores: dict[str, Any], meta: dict[str, Any], prior: list[dict[str, Any]]
) -> dict[str, Any]:
    if any(r["run_id"] == meta["run_id"] for r in prior):
        raise HistoryError(f"history already has run {meta['run_id']}")
    defs = definitions(cfg)
    if not prior:
        changes, epoch = ["initial release"], 1
    elif cfg.release_stage == "alpha":
        changes, epoch = [], 1
    else:
        changes = diff(prior[-1]["definitions"], defs)
        epoch = prior[-1]["epoch"] + (1 if changes else 0)
    return {
        "run_id": meta["run_id"], "generated_at": meta["generated_at"],
        "epoch": epoch, "version_break": bool(prior) and bool(changes), "changes": changes,
        "definitions": defs,
        "scores": {
            uc: {r["model"]: {"score": r["score"], "eligible": r["eligible"]}
                 for r in rows if r["eligible"]}
            for uc, rows in scores.items()
        },
    }


def summarize(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Compact view embedded in latest.json and rendered on the site."""
    runs = []
    for r in records:
        top = {}
        for uc, models in r["scores"].items():
            ranked = sorted((m for m, v in models.items() if v["eligible"]),
                            key=lambda m: (-models[m]["score"], m))
            top[uc] = {"model": ranked[0], "score": models[ranked[0]]["score"]} if ranked else None
        runs.append({
            "run_id": r["run_id"], "generated_at": r["generated_at"], "epoch": r["epoch"],
            "version_break": r["version_break"], "changes": r["changes"], "top": top,
        })
    return {"epoch": records[-1]["epoch"], "runs": runs}
