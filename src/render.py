"""Render the static site and latest.json from a single validated run."""
from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

from .config import Config

STYLE = "body{font-family:sans-serif;max-width:60rem;margin:2rem auto;padding:0 1rem}table{border-collapse:collapse;width:100%}td,th{border:1px solid #ccc;padding:.3rem .5rem;text-align:left}.low{color:#777}"


def _e(value: Any) -> str:
    return html.escape(str(value), quote=True)


def _safe_link(url: str | None, label: str) -> str:
    if url and url.startswith("https://"):
        return f'<a href="{_e(url)}" rel="noopener">{_e(label)}</a>'
    return _e(label)


def build_snapshot(cfg: Config, scores: dict[str, Any], meta: dict[str, Any]) -> dict[str, Any]:
    return {
        "meta": meta,
        "method": {
            "missing_score_penalty": cfg.missing_score_penalty,
            "minimum_weighted_coverage": cfg.minimum_weighted_coverage,
            "note": "Benchmark aggregate; not proof that a model does or does not benchmark-max.",
        },
        "benchmarks": {
            b.key: {
                "name": b.name, "use_case": b.use_case, "source": b.source,
                "dataset_id": b.dataset_id, "task_id": b.task_id, "metric": b.metric,
                "weight": b.weight, "scale": b.scale, "direction": b.direction,
                "protocol": b.protocol, "docs_url": b.docs_url,
            } for b in cfg.enabled_benchmarks()
        },
        "use_cases": {
            k: {"name": cfg.use_cases[k].get("name", k), "rows": rows} for k, rows in scores.items()
        },
    }


def render_html(snapshot: dict[str, Any]) -> str:
    meta, method = snapshot["meta"], snapshot["method"]
    parts = [
        f"<!doctype html><html lang=en><meta charset=utf-8><title>Anti-Maxing Benchmark Aggregate</title><style>{STYLE}</style>",
        "<h1>Anti-Maxing Benchmark Aggregate</h1>",
        f"<p>{_e(method['note'])}</p>",
        f"<p>Run {_e(meta['run_id'])} &middot; generated {_e(meta['generated_at'])} &middot; "
        f"config {_e(meta['config_hash'][:12])} &middot; revision {_e(meta['app_revision'])}</p>",
        "<p>Source revisions: " + _e(", ".join(f"{k}={v}" for k, v in sorted(meta["source_revisions"].items()))) + "</p>",
        f"<p>Weights are fixed (never renormalized). Unreported results score {_e(method['missing_score_penalty'])}; "
        f"rows need weighted coverage &ge; {_e(method['minimum_weighted_coverage'])} to be ranked.</p>",
    ]
    for uc in snapshot["use_cases"].values():
        parts.append(f"<h2>{_e(uc['name'])}</h2><table><tr><th>#<th>Model<th>Score<th>Coverage<th>Observed<th>Missing<th>Evidence</tr>")
        rank = 0
        for row in uc["rows"]:
            rank += row["eligible"]
            cls = "" if row["eligible"] else ' class=low'
            evidence = "; ".join(
                _safe_link(o["result_url"], f"{o['benchmark']}={o['normalized']:.1f} ({o['verification_status']})")
                for o in row["observations"]
            )
            parts.append(
                f"<tr{cls}><td>{rank if row['eligible'] else '–'}<td>{_e(row['model'])}<td>{row['score']:.2f}"
                f"<td>{row['weighted_coverage']:.2f}<td>{row['observed_count']}<td>{_e(', '.join(row['missing']))}<td>{evidence}</tr>"
            )
        parts.append("</table>")
    parts.append("<h2>Benchmarks</h2><ul>")
    for key, b in snapshot["benchmarks"].items():
        parts.append(f"<li>{_safe_link(b['docs_url'], b['name'])} ({_e(key)}): {_e(b['source'])} / {_e(b['dataset_id'])}, "
                     f"metric {_e(b['metric'])}, {_e(b['scale'])} {_e(b['direction'])}, weight {_e(b['weight'])}</li>")
    parts.append("</ul><p>Registry data courtesy of <a href=\"https://www.codesota.com\">CodeSOTA</a> (CC BY 4.0) where used.</p></html>")
    return "\n".join(parts)


def write_site(snapshot: dict[str, Any], out_dir: Path) -> None:
    """Write into a temp dir and swap files in, so a failed render never leaves partial output."""
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "data").mkdir(exist_ok=True)
    pages = {
        out_dir / "index.html": render_html(snapshot),
        out_dir / "data" / "latest.json": json.dumps(snapshot, indent=2, sort_keys=True) + "\n",
    }
    for path, content in pages.items():
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(content, encoding="utf-8")
        tmp.replace(path)
