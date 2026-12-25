"""Markdown job summary (GITHUB_STEP_SUMMARY): changed scores and failed/degraded sources."""
from __future__ import annotations

import re
from typing import Any

MAX_CHANGES = 25


def md(value: Any) -> str:
    """Escape remote text for a Markdown table cell (no HTML, no table/format breakout)."""
    text = re.sub(r"[\r\n]+", " ", str(value))
    return re.sub(r"([\\`*_{}\[\]<>()#+!|~&-])", r"\\\1", text)


def score_changes(snapshot: dict[str, Any], prior: dict[str, Any] | None) -> list[str]:
    """Rows of `use case | model | old -> new` for changed, added and removed eligible scores."""
    old_scores = (prior or {}).get("scores", {})
    lines: list[tuple[float, str]] = []
    for uc, data in snapshot["use_cases"].items():
        new = {r["model"]: r["score"] for r in data["rows"] if r["eligible"]}
        old = {m: v["score"] for m, v in old_scores.get(uc, {}).items() if v.get("eligible", True)}
        for model in sorted(set(new) | set(old)):
            if model in new and model in old:
                if new[model] == old[model]:
                    continue
                text, size = f"{old[model]:.2f} → {new[model]:.2f}", abs(new[model] - old[model])
            elif model in new:
                text, size = f"new ({new[model]:.2f})", new[model]
            else:
                text, size = f"removed (was {old[model]:.2f})", old[model]
            lines.append((size, f"| {md(data['name'])} | {md(model)} | {text} |"))
    lines.sort(key=lambda t: -t[0])
    return [line for _, line in lines]


def build_summary(snapshot: dict[str, Any], prior: dict[str, Any] | None) -> str:
    meta, hist = snapshot["meta"], snapshot["history"]
    out = [f"## Leaderboard refresh `{md(meta['run_id'])}`", ""]
    stage = "alpha preview" if snapshot["method"].get("release_stage") == "alpha" else f"epoch {hist['epoch']}"
    out.append(f"Run ID: `{meta['run_id']}` · {stage} · config `{meta['config_hash'][:12]}`")
    run = hist["runs"][-1]
    if run["version_break"]:
        out += ["", "**Version break** (scores are not comparable with earlier runs):"]
        out += [f"- {md(c)}" for c in run["changes"]]
    out += ["", "### Sources", "", "| Source | Status | Records |", "| --- | --- | --- |"]
    degraded = []
    for name, st in sorted(meta["source_status"].items()):
        if st["status"] != "ok":
            degraded.append(f"{name}: {st['status']}")
        out.append(f"| {md(name)} | {md(st['status'])} | {st['records']} |")
    if meta["cache_hits"]:
        degraded.append(f"{len(meta['cache_hits'])} response(s) served from cache, not fetched fresh")
    out += ["", "**Degraded:** " + (md("; ".join(degraded)) if degraded else "none"), ""]
    changes = score_changes(snapshot, prior)
    out.append(f"### Changed scores ({len(changes)})")
    if changes:
        out += ["", "| Use case | Model | Change |", "| --- | --- | --- |", *changes[:MAX_CHANGES]]
        if len(changes) > MAX_CHANGES:
            out.append(f"\n…and {len(changes) - MAX_CHANGES} more (see `data/latest.json`).")
    else:
        out.append("\nNo score changes.")
    return "\n".join(out) + "\n"


def failure_summary(error: Exception) -> str:
    return ("## Leaderboard refresh failed\n\nNo site was written; the previous deployment is "
            f"unchanged.\n\n**Error:** {md(error)}\n")
