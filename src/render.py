"""Render the static site and latest.json from a single validated run."""
from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Any

from . import history, scoring, site_assets
from .config import Config
from .models import model_key



def _e(value: Any) -> str:
    return html.escape(str(value), quote=True)


def _safe_link(url: str | None, label: str) -> str:
    if url and url.startswith("https://"):
        return f'<a href="{_e(url)}" rel="noopener">{_e(label)}</a>'
    return _e(label)


METHOD_TEXT = {
    "version": scoring.METHOD_VERSION,
    "formula": "category_score = sum(weight_i * (normalized_i if observed else penalty)); "
               "coverage = sum(weight_i for observed benchmarks). Weights are fixed and are never "
               "renormalized per model. Subcategory boards use the same rule with the subcategory's "
               "weights rescaled to sum to 1.",
    "matching": "Model names are matched across sources by a deterministic normalization (lower-case, "
                "provider prefix, dates, reasoning-effort and serving suffixes removed) plus reviewed "
                "aliases. When a source lists several variants of one model (for example reasoning "
                "efforts), the best-scoring variant is used for that benchmark and named in the evidence.",
    "ranking": "Eligible rows (coverage >= threshold) rank first by score, then coverage, then "
               "canonical model ID. Lower-coverage rows are shown flagged and unranked.",
    "meaning": "A 0-100 comparison index over the configured benchmarks. It does not claim that "
               "different benchmarks measure the same construct, and it is not proof that a model "
               "does or does not benchmark-max. A missing result is penalized, not read as a zero score.",
}


def build_snapshot(
    cfg: Config, scores: dict[str, Any], meta: dict[str, Any], records: list[dict[str, Any]] | None = None,
    sub_scores: dict[str, dict[str, list[dict[str, Any]]]] | None = None,
) -> dict[str, Any]:
    if records is None:
        records = [history.build_record(cfg, scores, meta, [])]
    subs = sub_scores if sub_scores is not None else scoring.subcategory_scores(cfg, scores)
    return {
        "meta": meta,
        "method": {
            "missing_score_penalty": cfg.missing_score_penalty,
            "minimum_weighted_coverage": cfg.minimum_weighted_coverage,
            "retention_days": cfg.retention_days,
            "min_watchlist_benchmarks": cfg.min_watchlist_benchmarks,
            "release_stage": cfg.release_stage,
            "note": "Benchmark aggregate; not proof that a model does or does not benchmark-max.",
            **METHOD_TEXT,
        },
        "history": history.summarize(records),
        "benchmarks": {
            b.key: {
                "name": b.name, "use_case": b.use_case, "subcategory": b.subcategory, "source": b.source,
                "dataset_id": b.dataset_id, "task_id": b.task_id, "metric": b.metric,
                "weight": b.weight, "scale": b.scale, "direction": b.direction,
                "protocol": b.protocol, "docs_url": b.docs_url, "license": b.license,
                "transform": scoring.describe_transform(b), "require_verified": b.require_verified,
                "deprecated": b.deprecated, "replaced_by": b.replaced_by,
            } for b in cfg.enabled_benchmarks()
        },
        "use_cases": {
            k: {"name": cfg.use_cases[k].get("name", k),
                "description": cfg.use_cases[k].get("description", ""), "rows": rows,
                "subcategories": {
                    sub: {**_sub_meta(sub, cfg.use_cases[k]["subcategories"][sub]), "rows": sub_rows}
                    for sub, sub_rows in subs.get(k, {}).items()
                }} for k, rows in scores.items()
        },
    }


def _sub_meta(key: str, value: Any) -> dict[str, str]:
    if isinstance(value, dict):
        return {"name": str(value.get("name", key)), "description": str(value.get("description", ""))}
    return {"name": str(value or key), "description": ""}


PALETTE = ("#6d5dfc", "#00b3a4", "#f59e0b", "#ec4899", "#3b82f6", "#10b981")
SOURCE_LABELS = {
    "codesota": "CodeSOTA", "huggingface": "Hugging Face", "hf_results": "Hugging Face",
    "hf_file": "Hugging Face", "github": "GitHub", "export": "Export",
}
# (predicate on a snapshot benchmark, attribution HTML); only attributions for sources in use are shown.
ATTRIBUTIONS = (
    (lambda b: b["source"] == "codesota",
     'Registry data courtesy of <a href="https://www.codesota.com">CodeSOTA</a> (CC BY 4.0)'),
    (lambda b: b["dataset_id"] == "lmarena-ai/leaderboard-dataset",
     'arena ratings from <a href="https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset">LMArena</a> (CC BY 4.0)'),
    (lambda b: b["dataset_id"] == "DuelLab/gamebench-2-results",
     'game results from <a href="https://huggingface.co/datasets/DuelLab/gamebench-2-results">GameBench 2</a> (CC BY 4.0)'),
    (lambda b: b["dataset_id"] == "3DTopia/3DGen-Leaderboard",
     '3D results from <a href="https://huggingface.co/spaces/3DTopia/3DGen-Leaderboard">Hi3DEval / 3DGen-Leaderboard</a> (MIT)'),
    (lambda b: b["dataset_id"] == "vectara/results",
     'hallucination data from <a href="https://github.com/vectara/hallucination-leaderboard">Vectara Hallucination '
     'Leaderboard</a> (Apache-2.0)'),
    (lambda b: b["dataset_id"] == "petergpt/bullshit-benchmark",
     'pushback data from <a href="https://github.com/petergpt/bullshit-benchmark">BullshitBench</a> (MIT)'),
    (lambda b: b["dataset_id"] == "HuggingAI4Engineering/cadgenbench-submissions",
     'CAD results from <a href="https://huggingface.co/datasets/HuggingAI4Engineering/cadgenbench-submissions">CADGenBench</a> (CC BY 4.0)'),
    (lambda b: "livebench" in str(b.get("docs_url") or ""),
     'contamination-free scores from <a href="https://livebench.ai">LiveBench</a> (CC BY 4.0)'),
    (lambda b: "epoch.ai" in str(b.get("docs_url") or ""),
     'benchmark hub data from <a href="https://epoch.ai/data/ai-benchmarking-dashboard">Epoch AI</a> (CC BY 4.0)'),
)
MEDALS = ("&#129351;", "&#129352;", "&#129353;")
ALPHA_NOTE = ("Alpha preview: methodology, benchmarks and weights may still change between runs, so earlier "
              "runs are not guaranteed to be comparable. Comparability epochs and version breaks are tracked "
              "from version 1.")
SEARCH_ICON = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">'
               '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>')
THEME_ICON = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">'
              '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>')
FAVICON = ("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' "
           "height='32' rx='8' fill='%236d5dfc'/%3E%3Cpath d='M8 22l5-8 4 5 3-4 4 7' stroke='white' stroke-width='2.5' "
           "fill='none' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E")


def display_name(model: str) -> str:
    """Model ID without the source qualifier added for unaliased IDs (full ID stays in the title)."""
    prefix, sep, rest = model.partition(":")
    name = rest if sep and prefix in SOURCE_LABELS and rest else model
    base, at, variant = name.partition("@reasoning=")
    return f"{base} · {variant} reasoning" if at and variant else name


def short_name(model: str) -> str:
    """Compact label for podium and bar charts: display name without the org prefix."""
    name = display_name(model)
    return name.split("/", 1)[1] if "/" in name.split(" ", 1)[0] else name


def row_name(row: dict[str, Any]) -> str:
    """Human-readable label for a row: a source's own display name for the model when one maps to
    the canonical key (e.g. "GPT-6.3 Astra" for gpt-6.3-astra), else the display form of the key."""
    names = sorted({re.sub(r"\s*\([^)]*\)|@.*$", "", o.get("model_id_as_reported") or "").strip()
                    for o in row.get("observations", [])})
    pretty = [n for n in names if " " in n and "/" not in n and model_key(n) == row["model"]]
    return pretty[0] if pretty else display_name(row["model"])


def _short(row: dict[str, Any]) -> str:
    name = row_name(row)
    return name.split("/", 1)[1] if "/" in name.split(" ", 1)[0] else name


def _row_source(row: dict[str, Any]) -> str:
    sources = sorted({o["source"] for o in row["observations"]})
    return ", ".join(SOURCE_LABELS.get(s, s) for s in sources)


def _ring(score: float, color: str) -> str:
    offset = 264 * (1 - max(0.0, min(score, 100.0)) / 100)
    return (f'<svg class="ring" viewBox="0 0 100 100" style="--c:{color}" aria-hidden="true">'
            '<circle class="track" cx="50" cy="50" r="42"/>'
            f'<circle class="val" cx="50" cy="50" r="42" stroke-dasharray="264" style="stroke-dashoffset:{offset:.1f}"/>'
            f'<text x="50" y="50">{score:.1f}</text></svg>')


def _podium(rows: list[dict[str, Any]], color: str) -> str:
    top = [r for r in rows if r["eligible"]][:3]
    if not top:
        return ""
    cards = "".join(
        f'<div class="card pod" title="{_e(r["model"])}">{_ring(r["score"], color)}'
        f'<div><div class="name" title="{_e(r["model"])}">{_e(_short(r))}</div><small>{_e(_row_source(r))} &middot; '
        f'coverage {r["weighted_coverage"]:.0%}</small></div><span class="medal" aria-label="rank {i + 1}">{MEDALS[i]}</span></div>'
        for i, r in enumerate(top)
    )
    return f'<div class="podium reveal">{cards}</div>'


def _top_bars(rows: list[dict[str, Any]], color: str, n: int = 10) -> str:
    top = [r for r in rows if r["eligible"]][:n] or rows[:n]
    bars = "".join(
        f'<div class="bar" title="{_e(r["model"])}"><span class="l">{_e(_short(r))}</span>'
        f'<span class="t"><i style="--w:{max(0.0, min(r["score"], 100.0)):.2f}%;--i:{i}"></i></span><b>{r["score"]:.1f}</b></div>'
        for i, r in enumerate(top)
    )
    return (f'<figure class="card reveal" style="--c:{color}"><figcaption>Top {len(top)} <span>score 0&ndash;100</span>'
            f'</figcaption><div class="bars">{bars}</div></figure>')


def _distribution(rows: list[dict[str, Any]], color: str) -> str:
    # Ranked rows only: partial-coverage rows carry penalties and would drag the distribution down.
    scores = sorted(r["score"] for r in rows if r["eligible"]) or sorted(r["score"] for r in rows)
    if not scores:
        return ""
    # Zoom the axis onto the populated range so tightly clustered boards stay readable.
    lo = max(0.0, min(90.0, (min(scores) // 5) * 5))
    width = (100 - lo) / 10
    bins = [0] * 10
    for s in scores:
        bins[min(int(max(s - lo, 0) // width), 9)] += 1
    peak = max(bins)
    cols = "".join(
        f'<span style="--h:{c / peak * 100:.1f}%;--i:{i}" title="{lo + i * width:.0f}&ndash;{lo + (i + 1) * width:.0f}: '
        f'{c} model{"" if c == 1 else "s"}"><i></i></span>' for i, c in enumerate(bins)
    )
    mid = len(scores) // 2
    median = scores[mid] if len(scores) % 2 else (scores[mid - 1] + scores[mid]) / 2
    mean = sum(scores) / len(scores)
    return (f'<figure class="card reveal" style="--c:{color}"><figcaption>Score distribution <span>{len(scores)} models'
            f'</span></figcaption><div class="hist" role="img" aria-label="Histogram of scores from {lo:.0f} to 100">'
            f'{cols}</div><div class="axis"><span>{lo:.0f}</span><span>{(lo + 100) / 2:.0f}</span><span>100</span></div>'
            f'<div class="stats"><div><b>{scores[-1]:.1f}</b><span>best</span></div><div><b>{median:.1f}</b>'
            f'<span>median</span></div><div><b>{mean:.1f}</b><span>mean</span></div></div></figure>')


def _as_reported(o: dict[str, Any]) -> str:
    return f"as reported by the source: {o.get('model_id_as_reported', '')}"


def _panel(key: str, rows: list[dict[str, Any]], color: str, threshold: Any) -> str:
    if not any(r["eligible"] for r in rows):
        notice = ('<div class="card notice reveal"><b>No model is ranked on this board yet.</b> '
                  f'A model needs results covering at least {_e(threshold)} of the board&rsquo;s weight, and no model '
                  'appears in enough of its benchmarks. The subcategory views rank models within each area; '
                  'partial-coverage rows are listed below, unranked.</div>')
        return notice + _table(key, rows, color)
    return (f'{_podium(rows, color)}<div class="grid2">{_top_bars(rows, color)}'
            f'{_distribution(rows, color)}</div>{_table(key, rows, color)}')


def _table(key: str, rows: list[dict[str, Any]], color: str) -> str:
    show_cov = len({r["weighted_coverage"] for r in rows}) > 1
    show_src = len({_row_source(r) for r in rows}) > 1
    body, rank = [], 0
    for row in rows:
        rank += row["eligible"]
        evidence = "".join(
            f'<span class="chip" title="{_e(_as_reported(o))}">' + _safe_link(
                o["result_url"], f"{o['benchmark']} {o['normalized']:.1f} · {o['verification_status']}"
                + (f" · best of {o['variants_considered']}: {o['model_id_as_reported']}"
                   if o.get("variants_considered", 1) > 1 else "")
            ) + "</span>"
            for o in row["observations"]
        ) + "".join(f'<span class="chip miss">missing {_e(m)}</span>' for m in row["missing"])
        flag = "" if row["eligible"] else ' <span class="badge">unranked</span>'
        name = row_name(row)
        body.append(
            f'<tr{"" if row["eligible"] else " class=low"} data-model="{_e(row["model"].lower())} {_e(name.lower())}" '
            f'data-rank="{rank if row["eligible"] else 10 ** 6}" data-score="{row["score"]}" '
            f'data-coverage="{row["weighted_coverage"]}" data-name="{_e(name.lower())}">'
            f'<td class="rank">{rank if row["eligible"] else "–"}</td>'
            f'<td class="model" title="{_e(row["model"])}">{_e(name)}{flag}</td>'
            f'<td><div class="score"><b>{row["score"]:.2f}</b><span class="t"><i style="--w:'
            f'{max(0.0, min(row["score"], 100.0)):.2f}%"></i></span></div></td>'
            + (f'<td class="num">{row["weighted_coverage"]:.2f}</td>' if show_cov else "")
            + (f'<td class="nowrap">{_e(_row_source(row))}</td>' if show_src else "")
            + f'<td class="ev-col"><div class="ev">{evidence}</div></td></tr>'
        )
    head = ('<th data-key="rank" aria-sort="ascending"><button>#</button></th><th data-key="name"><button>Model</button></th>'
            '<th data-key="score"><button>Score</button></th>'
            + ('<th data-key="coverage"><button>Coverage</button></th>' if show_cov else "")
            + ('<th>Source</th>' if show_src else "") + '<th class="ev-col">Evidence</th>')
    return (f'<div class="card table-card reveal" data-table style="--c:{color}"><div class="toolbar">'
            f'<label class="search">{SEARCH_ICON}<input type="search" placeholder="Search models…" '
            f'aria-label="Search models in {_e(key)}"></label><span class="count">{len(rows)} models</span></div>'
            f'<div class="scroll"><table><thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody></table></div>'
            '<button class="more" type="button" hidden></button></div>')


def _trend(runs: list[dict[str, Any]], names: dict[str, str], colors: dict[str, str]) -> str:
    if len(runs) < 2:
        return '<p class="sub">The trend chart appears once at least two refreshes have been published.</p>'
    w, h, pad = 720, 240, 36
    x = lambda i: pad + i * (w - 2 * pad) / (len(runs) - 1)  # noqa: E731
    y = lambda s: h - pad - max(0.0, min(s, 100.0)) / 100 * (h - 2 * pad)  # noqa: E731
    grid = "".join(f'<line x1="{pad}" x2="{w - pad}" y1="{y(v):.1f}" y2="{y(v):.1f}"/>'
                   f'<text x="4" y="{y(v) + 4:.1f}">{v}</text>' for v in (0, 25, 50, 75, 100))
    breaks = "".join(f'<line class="brk" x1="{x(i):.1f}" x2="{x(i):.1f}" y1="{pad / 2}" y2="{h - pad}">'
                     f'<title>version break: {_e(run["run_id"])}</title></line>'
                     for i, run in enumerate(runs) if run["version_break"])
    lines, legend = [], []
    for uc, color in colors.items():
        pts = [(i, run["top"][uc]) for i, run in enumerate(runs) if run["top"].get(uc)]
        if not pts:
            continue
        d = " ".join(f'{"M" if j == 0 else "L"}{x(i):.1f},{y(t["score"]):.1f}' for j, (i, t) in enumerate(pts))
        dots = "".join(f'<circle cx="{x(i):.1f}" cy="{y(t["score"]):.1f}" r="4" fill="{color}"><title>'
                       f'{_e(names.get(uc, uc))}: {_e(display_name(t["model"]))} {t["score"]:.2f} ({_e(runs[i]["run_id"])})'
                       '</title></circle>' for i, t in pts)
        lines.append(f'<path d="{d}" stroke="{color}"/>{dots}')
        legend.append(f'<span style="--c:{color}"><i></i>{_e(names.get(uc, uc))}</span>')
    labels = "".join(f'<text x="{x(i) - 24:.1f}" y="{h - 10}">{_e(run["run_id"][:8])}</text>'
                     for i, run in enumerate(runs) if len(runs) <= 8 or i in (0, len(runs) - 1))
    return (f'<figure class="card reveal"><figcaption>Leader score per use case <span>dashed = version break</span>'
            f'</figcaption><svg class="trend" viewBox="0 0 {w} {h}" role="img" aria-label="Leader score trend">'
            f'<g class="grid">{grid}</g>{breaks}{"".join(lines)}{labels}</svg>'
            f'<div class="legend">{"".join(legend)}</div></figure>')


def render_html(snapshot: dict[str, Any]) -> str:
    meta, method, hist = snapshot["meta"], snapshot["method"], snapshot["history"]
    use_cases = snapshot["use_cases"]
    colors = {k: PALETTE[i % len(PALETTE)] for i, k in enumerate(use_cases)}
    names = {k: uc["name"] for k, uc in use_cases.items()}
    models = {
        r["model"]
        for uc in use_cases.values()
        for rows in (uc["rows"], *(sub["rows"] for sub in (uc.get("subcategories") or {}).values()))
        for r in rows
    }
    sources = sorted({b["source"] for b in snapshot["benchmarks"].values()})
    generated = str(meta["generated_at"])
    alpha = method.get("release_stage") == "alpha"
    stage_label = "alpha preview" if alpha else f'epoch {hist["epoch"]}'
    p: list[str] = [
        "<!doctype html><html lang=en><head><meta charset=utf-8>"
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        "<title>Anti-Maxing Benchmark Aggregate</title>"
        f'<meta name="description" content="{_e(method["note"])}">'
        '<meta name="theme-color" content="#6d5dfc">'
        f'<link rel="icon" href="{FAVICON}"><style>{site_assets.CSS}</style>'
        "<script>try{var t=localStorage.getItem('theme');if(t)document.documentElement.setAttribute('data-theme',t)}"
        "catch(e){}</script></head><body>",
        '<header class="topbar"><div class="wrap"><a class="brand" href="#top"><span class="logo"></span>Anti-Maxing</a>'
        '<nav class="nav" aria-label="Sections"><a href="#boards">Leaderboards</a><a href="#sources">Sources</a>'
        '<a href="#history">History</a><a href="#method">Methodology</a></nav>'
        f'<button class="iconbtn" id="theme" type="button" aria-label="Toggle dark mode">{THEME_ICON}</button></div></header>',
        '<section class="hero" id="top"><span class="blob b1"></span><span class="blob b2"></span><span class="blob b3"></span>'
        f'<div class="wrap"><span class="eyebrow"><span class="dot"></span>Updated {_e(generated[:10])} &middot; '
        f'{_e(stage_label)}</span>'
        '<h1>Anti-Maxing <span class="grad">Benchmark Aggregate</span></h1>'
        f'<p class="lede">{_e(method["note"])} Scores are rebuilt from maintainer-published results with full provenance.</p>'
        '<div class="kpis">'
        f'<div class="card kpi reveal"><b data-count="{len(models)}">{len(models)}</b><span>models scored</span></div>'
        f'<div class="card kpi reveal"><b data-count="{len(use_cases)}">{len(use_cases)}</b><span>categories</span></div>'
        f'<div class="card kpi reveal"><b data-count="{len(snapshot["benchmarks"])}">{len(snapshot["benchmarks"])}</b>'
        '<span>benchmarks</span></div>'
        f'<div class="card kpi reveal"><b data-count="{len(sources)}">{len(sources)}</b><span>data sources</span></div>'
        "</div></div></section>",
        '<main class="wrap"><section id="boards"><h2>Leaderboards</h2>'
        f'<p class="sub">Weights are fixed (never renormalized). Unreported results score {_e(method["missing_score_penalty"])}; '
        f'rows need weighted coverage &ge; {_e(method["minimum_weighted_coverage"])} to be ranked.</p>',
        '<div class="tabs" role="tablist" aria-label="Use cases">' + "".join(
            f'<button class="tab" role="tab" type="button" id="tab-{_e(k)}" aria-controls="uc-{_e(k)}" '
            f'aria-selected="{"true" if i == 0 else "false"}" style="--c:{colors[k]}"><i></i>{_e(uc["name"])}</button>'
            for i, (k, uc) in enumerate(use_cases.items())) + "</div>",
    ]
    for key, uc in use_cases.items():
        color = colors[key]
        benches = [b for b in snapshot["benchmarks"].values() if b["use_case"] == key]
        chips = "".join(f'<span class="chip src">{_safe_link(b["docs_url"], b["name"])} &middot; '
                        f'{b["weight"]:.0%}</span>' for b in benches)
        threshold = method["minimum_weighted_coverage"]
        subs = uc.get("subcategories") or {}
        if subs:
            views = [("all", "Combined", "All subcategories, fixed weights", uc["rows"])] + [
                (s, v["name"], v.get("description") or ", ".join(
                    b["name"] for b in benches if b.get("subcategory") == s), v["rows"]) for s, v in subs.items()]
            default = next((i for i, v in enumerate(views) if any(r["eligible"] for r in v[3])), 0)
            bar = (f'<div class="subtabs" role="tablist" aria-label="{_e(uc["name"])} views">' + "".join(
                f'<button class="stab" role="tab" type="button" id="st-{_e(key)}-{_e(s)}" '
                f'aria-controls="sp-{_e(key)}-{_e(s)}" aria-selected="{"true" if i == default else "false"}"'
                f'{" data-default" if i == default else ""}>{_e(n)}</button>'
                for i, (s, n, _, _) in enumerate(views)) + "</div>")
            body = bar + "".join(
                f'<section class="subpanel" id="sp-{_e(key)}-{_e(s)}" role="tabpanel" aria-labelledby="st-{_e(key)}-{_e(s)}">'
                f'<p class="sub subdesc">{_e(d)}</p>{_panel(f"{key}-{s}", r, color, threshold)}</section>'
                for s, n, d, r in views)
        else:
            body = _panel(key, uc["rows"], color, threshold)
        p.append(
            f'<article class="board" id="uc-{_e(key)}" role="tabpanel" aria-labelledby="tab-{_e(key)}" style="--c:{color}">'
            f'<div class="board-head"><div><h2>{_e(uc["name"])}</h2>'
            f'<p class="sub" style="margin:0">{_e(uc.get("description") or "")}</p></div><div class="chips">{chips}</div></div>'
            f'{body}</article>'
        )
    p.append("</section>")

    status = meta.get("source_status") or {}
    coverage = meta.get("benchmark_coverage") or {}
    revisions = meta.get("source_revisions") or {}
    p.append('<section id="sources"><h2>Data sources</h2><p class="sub">Every refresh pins each source to an '
             'immutable revision; any fetch or schema failure keeps the previous deployment.</p><div class="cards">')
    for key, b in snapshot["benchmarks"].items():
        st = status.get(b["source"], {})
        rev = next((v for k, v in revisions.items() if k == b["source"] or k.endswith(":" + b["dataset_id"])
                    or k.endswith(":" + key)), "")
        cov = coverage.get(key, {})
        p.append(
            f'<div class="card src-card reveal"><h3><span class="status{"" if st.get("status", "ok") == "ok" else " bad"}">'
            f'</span>{_safe_link(b["docs_url"], b["name"])}</h3>'
            f'<p>{_e(SOURCE_LABELS.get(b["source"], b["source"]))} &middot; <code>{_e(b["dataset_id"])}</code></p>'
            f'<p>Metric <code>{_e(b["metric"])}</code> &middot; {_e(names.get(b["use_case"], b["use_case"]))}</p>'
            + (f'<p>{_e(cov["models_observed"])} models observed</p>' if cov else "")
            + (f'<p>Revision <code>{_e(str(rev)[:12])}</code></p>' if rev else "") + "</div>"
        )
    p.append("</div></section>")

    p.append('<section id="history"><h2>Change log and history</h2>'
             + (f'<p class="sub">{_e(ALPHA_NOTE)}</p>' if alpha else
                f'<p class="sub">Comparability epoch {_e(hist["epoch"])}. A version break means scores before it are not '
                "comparable with scores after it.</p>"))
    p.append(_trend(hist["runs"], names, colors))
    p.append('<div class="card table-card reveal" style="margin-top:14px"><div class="scroll"><table><thead><tr>'
             "<th>Run</th><th>Epoch</th><th>Changes</th><th>Leaders</th></tr></thead><tbody>")
    for run in reversed(hist["runs"]):
        mark = '<span class="badge">&#9888; version break</span> ' if run["version_break"] else ""
        top = "".join(f'<span class="chip">{_e(names.get(uc, uc))}: {_e(display_name(t["model"]))} {t["score"]:.2f}</span>'
                      for uc, t in run["top"].items() if t)
        p.append(f'<tr><td class="num">{_e(run["run_id"])}</td><td class="num">{_e(run["epoch"])}</td>'
                 f'<td>{mark}{_e("; ".join(run["changes"]) or "none")}</td><td><div class="ev">{top}</div></td></tr>')
    p.append("</tbody></table></div></div></section>")

    p.append('<section id="method" class="method"><h2>Methodology</h2>'
             f'<p class="note">{_e(method["meaning"])}</p><p>{_e(method["formula"])}</p>'
             f'<p>{_e(method.get("matching", ""))}</p><p>{_e(method["ranking"])}</p>'
             f'<p>Method version {_e(method["version"])}. Unreported results score {_e(method["missing_score_penalty"])}; '
             f'eligibility threshold {_e(method["minimum_weighted_coverage"])}; rolling freshness cutoff '
             f'{_e(method.get("retention_days", 730))} days; multi-benchmark boards require at least '
             f'{_e(method.get("min_watchlist_benchmarks", 1))} benchmark(s) to appear.</p><h3>Benchmarks</h3>')
    for key, b in snapshot["benchmarks"].items():
        policy = "verified results only" if b["require_verified"] else "all verification states shown"
        lic = f" · license {_e(b['license'])}" if b.get("license") else ""
        p.append(f'<details><summary>{_e(b["name"])} <span class="chip">{_e(key)}</span></summary>'
                 f'<p>{_safe_link(b["docs_url"], "Benchmark documentation")} &middot; {_e(b["source"])} / '
                 f'{_e(b["dataset_id"])}, metric {_e(b["metric"])}, weight {_e(b["weight"])}{lic}; {_e(policy)}.</p>'
                 + (f'<p>Protocol: {_e(b["protocol"])}</p>' if b.get("protocol") else "")
                 + f'<p>transform: {_e(b["transform"])}</p></details>')
    p.append("</section></main>")

    p.append(
        '<footer><div class="wrap">'
        f'<p>Run <code>{_e(meta["run_id"])}</code> &middot; generated {_e(generated)} &middot; config '
        f'<code>{_e(meta["config_hash"][:12])}</code> &middot; revision <code>{_e(str(meta["app_revision"])[:12])}</code> '
        '&middot; <a href="data/latest.json">latest.json</a></p>'
        "<p>Source revisions: " + _e(", ".join(f"{k}={v}" for k, v in sorted(revisions.items()))) + "</p>"
        "<p>" + "; ".join(text for pred, text in ATTRIBUTIONS if any(pred(b) for b in snapshot["benchmarks"].values()))
        + ".</p>"
        f"</div></footer><script>{site_assets.JS}</script></body></html>"
    )
    return "\n".join(p)


def write_site(snapshot: dict[str, Any], out_dir: Path, records: list[dict[str, Any]] = ()) -> None:
    """Write into a temp dir and swap files in, so a failed render never leaves partial output."""
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "data").mkdir(exist_ok=True)
    pages = {
        out_dir / "index.html": render_html(snapshot),
        out_dir / "data" / "latest.json": json.dumps(snapshot, indent=2, sort_keys=True) + "\n",
    }
    if records:
        hist_dir = out_dir / "data" / "history"
        hist_dir.mkdir(exist_ok=True)
        keep = {f"{rec['run_id']}.json" for rec in records}
        for stale in hist_dir.glob("*.json"):
            if stale.name not in keep:
                stale.unlink()
    for rec in records:
        pages[out_dir / "data" / "history" / f"{rec['run_id']}.json"] = json.dumps(rec, indent=2, sort_keys=True) + "\n"
    for path, content in pages.items():
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(content, encoding="utf-8")
        tmp.replace(path)
