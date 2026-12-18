"""Refresh entry point: fetch, validate, score, render. Any failure exits non-zero without writing output."""
from __future__ import annotations

import argparse
import hashlib
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import render, scoring
from .config import Config, load_config
from .sources import codesota, huggingface
from .sources.base import RawScore, SourceError


def collect(cfg: Config, fetched_at: str) -> tuple[list[RawScore], dict[str, str]]:
    raws: list[RawScore] = []
    revisions: dict[str, str] = {}
    enabled = cfg.enabled_benchmarks()

    cs_benches = [b for b in enabled if b.source == "codesota"]
    if cs_benches:
        cs_cfg = cfg.sources["codesota"]
        sha, registry = codesota.fetch_registry(cs_cfg)
        revisions["codesota"] = sha
        raws += codesota.parse_registry(registry, cs_benches, sha, fetched_at, cs_cfg)

    hf_cfg = cfg.sources.get("huggingface", {})
    token = os.environ.get(hf_cfg.get("api_key_env", "")) or None
    for bench in (b for b in enabled if b.source == "huggingface"):
        _, rows = huggingface.fetch(bench, hf_cfg, fetched_at, token)
        revisions[f"huggingface:{bench.dataset_id}"] = fetched_at
        raws += rows
    return raws, revisions


def _app_revision() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def run(config_path: Path, out_dir: Path, raws_override=None) -> dict:
    cfg = load_config(config_path)
    if not cfg.enabled_benchmarks():
        raise SourceError("no benchmarks are enabled; verify and enable source mappings in config.yaml")
    now = datetime.now(timezone.utc)
    fetched_at = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    raws, revisions = raws_override if raws_override else collect(cfg, fetched_at)
    scores = scoring.score_run(cfg, raws)
    meta = {
        "run_id": now.strftime("%Y%m%dT%H%M%SZ"), "generated_at": fetched_at,
        "config_hash": hashlib.sha256(config_path.read_bytes()).hexdigest(),
        "source_revisions": revisions, "app_revision": _app_revision(),
        "source_status": {s: "ok" for s in sorted({r.source for r in raws})},
    }
    snapshot = render.build_snapshot(cfg, scores, meta)
    render.write_site(snapshot, out_dir)
    return snapshot


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config", type=Path, default=Path("config.yaml"))
    p.add_argument("--out", type=Path, default=Path("build/site"))
    args = p.parse_args(argv)
    try:
        run(args.config, args.out)
    except Exception as e:  # fail closed: leave last published site untouched
        print(f"refresh failed: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
