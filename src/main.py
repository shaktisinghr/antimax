"""Refresh entry point: fetch, validate, score, render. Any failure exits non-zero without writing output."""
from __future__ import annotations

import argparse
import hashlib
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import history, render, scoring, summary
from .config import Config, load_config
from .sources import codesota, export, github_file, hf_file, hf_results, huggingface
from .sources.base import Cache, RawScore, SourceError


def collect(
    cfg: Config, fetched_at: str, cache: Cache | None = None, now: datetime | None = None
) -> tuple[list[RawScore], dict[str, str]]:
    raws: list[RawScore] = []
    revisions: dict[str, str] = {}
    enabled = cfg.enabled_benchmarks()

    cs_benches = [b for b in enabled if b.source == "codesota"]
    if cs_benches:
        cs_cfg = cfg.sources["codesota"]
        sha, registry = codesota.fetch_registry(
            cs_cfg, cache=cache, token=os.environ.get("GITHUB_TOKEN") or None
        )
        revisions["codesota"] = sha
        raws += codesota.parse_registry(registry, cs_benches, sha, fetched_at, cs_cfg)

    hf_cfg = cfg.sources.get("huggingface", {})
    token = os.environ.get(hf_cfg.get("api_key_env", "")) or None
    for bench in (b for b in enabled if b.source == "huggingface"):
        revision, rows = huggingface.fetch(bench, hf_cfg, fetched_at, token, cache=cache)
        revisions[f"huggingface:{bench.dataset_id}"] = revision
        raws += rows

    for bench in (b for b in enabled if b.source == "export"):
        revision, rows = export.fetch(bench, cfg.sources["export"], fetched_at, cache=cache)
        revisions[f"export:{bench.key}"] = revision
        raws += rows

    gh_token = os.environ.get("GITHUB_TOKEN") or None
    for bench in (b for b in enabled if b.source == "github"):
        revision, rows = github_file.fetch(bench, fetched_at, gh_token, cache=cache)
        revisions[f"github:{bench.repo}"] = revision
        raws += rows

    hr_cfg = cfg.sources.get("hf_results", {})
    hr_token = os.environ.get(hr_cfg.get("api_key_env", "")) or None
    for bench in (b for b in enabled if b.source == "hf_results"):
        revision, rows = hf_results.fetch(
            bench, hr_cfg, fetched_at, hr_token, cache=cache,
            retention_days=cfg.retention_days, now=now,
        )
        revisions[f"hf_results:{bench.dataset_id}"] = revision
        raws += rows

    hf_file_cfg = cfg.sources.get("hf_file", {})
    hf_file_token = os.environ.get(hf_file_cfg.get("api_key_env", "")) or None
    for bench in (b for b in enabled if b.source == "hf_file"):
        revision, rows = hf_file.fetch(bench, hf_file_cfg, fetched_at, hf_file_token, cache=cache)
        revisions[f"hf_file:{bench.key}"] = revision
        raws += rows
    return raws, revisions


def _app_revision() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def source_status(cfg: Config, raws: list[RawScore]) -> dict[str, dict]:
    """Per-source fetch outcome derived from what was actually parsed, not assumed."""
    status = {}
    for source in sorted({b.source for b in cfg.enabled_benchmarks()}):
        count = sum(1 for r in raws if r.source == source)
        status[source] = {"status": "ok" if count else "no_data", "records": count}
    return status


def benchmark_coverage(
    cfg: Config, scores: dict, sub_scores: dict | None = None
) -> dict[str, dict]:
    """Per benchmark: how many scored models across the use case's boards have an observation."""
    out = {}
    for b in cfg.enabled_benchmarks():
        boards = [scores.get(b.use_case, [])]
        if sub_scores and b.use_case in sub_scores:
            boards.extend(sub_scores[b.use_case].values())
        all_models: set[str] = set()
        observed_models: set[str] = set()
        for rows in boards:
            for r in rows:
                all_models.add(r["model"])
                if any(o["benchmark"] == b.key for o in r["observations"]):
                    observed_models.add(r["model"])
        out[b.key] = {
            "models_observed": len(observed_models),
            "models_in_use_case": len(all_models),
            "coverage_fraction": round(len(observed_models) / len(all_models), 4) if all_models else 0.0,
        }
    return out


def _append(path: str | os.PathLike | None, text: str) -> None:
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(text)


def run(
    config_path: Path, out_dir: Path, raws_override=None, cache_dir: Path | None = None,
    history_dir: Path | None = None, summary_path: str | os.PathLike | None = None,
) -> dict:
    cfg = load_config(config_path)
    if not cfg.enabled_benchmarks():
        raise SourceError("no benchmarks are enabled; verify and enable source mappings in config.yaml")
    now = datetime.now(timezone.utc)
    fetched_at = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    cache = Cache(cache_dir) if cache_dir else None
    raws, revisions = raws_override if raws_override else collect(cfg, fetched_at, cache, now=now)
    scores, sub_scores = scoring.score_all(cfg, raws, now=now)
    meta = {
        "run_id": now.strftime("%Y%m%dT%H%M%SZ"), "generated_at": fetched_at,
        "config_hash": hashlib.sha256(config_path.read_bytes()).hexdigest(),
        "source_revisions": revisions, "app_revision": _app_revision(),
        "source_status": source_status(cfg, raws),
        "cache_hits": sorted(cache.hits) if cache else [],
        "benchmark_coverage": benchmark_coverage(cfg, scores, sub_scores),
    }
    prior = history.prune(history.load(history_dir), now, cfg.retention_days)
    records = [*prior, history.build_record(cfg, scores, meta, prior)]
    snapshot = render.build_snapshot(cfg, scores, meta, records, sub_scores=sub_scores)
    render.write_site(snapshot, out_dir, records)
    _append(summary_path, summary.build_summary(snapshot, prior[-1] if prior else None))
    _append(os.environ.get("GITHUB_OUTPUT"), f"run_id={meta['run_id']}\n")
    return snapshot


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config", type=Path, default=Path("config.yaml"))
    p.add_argument("--out", type=Path, default=Path("build/site"))
    p.add_argument("--cache-dir", type=Path, default=None, help="optional on-disk fetch cache")
    p.add_argument("--history-dir", type=Path, default=None,
                   help="directory of prior date-stamped history records (read-only)")
    p.add_argument("--summary", default=os.environ.get("GITHUB_STEP_SUMMARY"),
                   help="Markdown file to append the run summary to")
    args = p.parse_args(argv)
    try:
        run(args.config, args.out, cache_dir=args.cache_dir, history_dir=args.history_dir,
            summary_path=args.summary)
    except Exception as e:  # fail closed: leave last published site untouched
        print(f"refresh failed: {e}", file=sys.stderr)
        _append(args.summary, summary.failure_summary(e))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
