"""Hugging Face Hub results dataset laid out as `<org>/<model>/results_<timestamp>.json`.

Used by maintainer-run leaderboards such as Vectara's hallucination leaderboard
(`vectara/results`). The dataset is pinned to the commit SHA reported by the Hub at the start
of the run, and every file is read from that SHA. For each model directory only the latest
results file (by its timestamped name) is used; when a retention window is active, files older
than the cutoff are skipped before fetching. Rows are produced by the maintainer's own harness,
so they are recorded as verified.
"""
from __future__ import annotations

import datetime as dt
import math
import re
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable

from ..config import Benchmark
from .base import Cache, RawScore, SourceError, http_get_json

MAX_WORKERS = 8
RESULT_FILE = re.compile(r"(?P<model>[^/]+/[^/]+)/results_(?P<stamp>[^/]+)\.json")


def _stamp_date(stamp: str) -> dt.date | None:
    if re.match(r"\d{4}-\d{2}-\d{2}", stamp):
        try:
            return dt.date.fromisoformat(stamp[:10])
        except ValueError:
            return None
    return None


def latest_files(
    siblings: Any, key: str, cutoff: dt.date | None = None
) -> dict[str, tuple[str, str]]:
    """Map model ID -> (file path, timestamp) for the newest in-window results file per model."""
    if not isinstance(siblings, list):
        raise SourceError(f"{key}: dataset file listing is not a list")
    latest: dict[str, tuple[str, str]] = {}
    for entry in siblings:
        path = entry.get("rfilename") if isinstance(entry, dict) else None
        m = RESULT_FILE.fullmatch(path) if isinstance(path, str) else None
        if m and (m["model"] not in latest or m["stamp"] > latest[m["model"]][1]):
            latest[m["model"]] = (path, m["stamp"])
    if not latest:
        raise SourceError(f"{key}: no results files found in dataset")
    if cutoff is not None:
        latest = {
            model: pair for model, pair in latest.items()
            if (d := _stamp_date(pair[1])) is None or d >= cutoff
        }
        if not latest:
            raise SourceError(f"{key}: no results files within retention cutoff ({cutoff.isoformat()})")
    return latest


def extract(payload: Any, field_path: str, key: str, path: str) -> float:
    value = payload
    for part in field_path.split("."):
        value = value.get(part) if isinstance(value, dict) else None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise SourceError(f"{key}: {path} has no finite {field_path}")
    return float(value)


def fetch(
    bench: Benchmark, source_cfg: dict[str, Any], fetched_at: str, token: str | None = None,
    get: Callable[..., Any] = http_get_json, cache: Cache | None = None,
    retention_days: int | None = None, now: dt.datetime | None = None,
) -> tuple[str, list[RawScore]]:
    base = source_cfg.get("base_url", "https://huggingface.co").rstrip("/")
    headers = {"Authorization": f"Bearer {token}"} if token else None
    info = get(f"{base}/api/datasets/{bench.dataset_id}", headers=headers)
    sha = info.get("sha") if isinstance(info, dict) else None
    if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise SourceError(f"{bench.key}: could not resolve dataset revision for {bench.dataset_id}")
    cutoff = (now.date() - dt.timedelta(days=retention_days)) if (retention_days and now) else None
    out: list[RawScore] = []
    files = sorted(latest_files(info.get("siblings"), bench.key, cutoff=cutoff).items())

    def load(path: str) -> Any:
        url = f"{base}/datasets/{bench.dataset_id}/resolve/{sha}/{urllib.parse.quote(path)}"
        fetch_one = lambda: get(url, headers=headers)  # noqa: E731
        return cache.get_or_fetch(("hf_results", bench.dataset_id, sha, path), fetch_one) if cache else fetch_one()

    # One small file per model, so fetch concurrently; a failure in any file fails the run.
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        payloads = list(pool.map(load, [path for _, (path, _) in files]))
    for (model_id, (path, stamp)), payload in zip(files, payloads):
        date = stamp[:10] if re.match(r"\d{4}-\d{2}-\d{2}", stamp) else None
        out.append(RawScore(
            source="hf_results", source_record_id=f"{bench.dataset_id}:{path}", source_revision=sha,
            fetched_at=fetched_at, model_id=model_id, benchmark_key=bench.key,
            source_dataset_id=bench.dataset_id, task_id=bench.task_id, metric=bench.metric,
            raw_value=extract(payload, bench.value_field or "value", bench.key, path),
            raw_unit=bench.scale, evaluation_date=date, verification_status="verified",
            evaluation_protocol=bench.protocol,
            result_url=f"{base}/datasets/{bench.dataset_id}/blob/{sha}/{urllib.parse.quote(path)}",
        ))
    return sha, out
