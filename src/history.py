"""Date-stamped history snapshots and version-break detection.

Each run yields one immutable record (`data/history/<run_id>.json`). A record stores the
scoring-relevant definitions it was computed with; when they differ from the previous record
the run starts a new comparability epoch and is marked as a version break, so trends are never
implied across a change in benchmark, protocol, weights, penalty, threshold, aliases or formula.

Retention: every record is kept. Records are never rewritten; a run ID collision fails the run.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from .config import Config
from .scoring import METHOD_VERSION

BENCH_FIELDS = (
    "enabled", "source", "dataset_id", "task_id", "metric", "weight", "scale", "direction",
    "min", "max", "protocol", "require_verified", "deprecated", "replaced_by",
    "repo", "path", "model_field", "value_field", "subcategory", "repo_type", "rows_field", "row_filter",
)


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
    for field in ("method_version", "missing_score_penalty", "minimum_weighted_coverage", "model_matching"):
        if prev.get(field, "exact" if field == "model_matching" else None) != cur[field]:
            out.append(f"{field} changed: {prev.get(field)!r} -> {cur[field]!r}")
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
    if prior:
        changes = diff(prior[-1]["definitions"], defs)
        epoch = prior[-1]["epoch"] + (1 if changes else 0)
    else:
        changes, epoch = ["initial release"], 1
    return {
        "run_id": meta["run_id"], "generated_at": meta["generated_at"],
        "epoch": epoch, "version_break": bool(prior) and bool(changes), "changes": changes,
        "definitions": defs,
        "scores": {
            uc: {r["model"]: {"score": r["score"], "eligible": r["eligible"]} for r in rows}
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
