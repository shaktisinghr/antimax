"""Hugging Face dataset-leaderboard adapter.

Expected response (verify against the live API before enabling a benchmark): a JSON
list of entries with `modelId` and numeric `value`, and optionally `verified`,
`date`, `filename`, `notes`, `source.url`, and `task_id`.
"""
from __future__ import annotations

import math
import urllib.parse
from typing import Any, Callable

from ..config import Benchmark
from .base import RawScore, SourceError, http_get_json


def parse_leaderboard(
    payload: Any, bench: Benchmark, revision: str, fetched_at: str, base_url: str
) -> list[RawScore]:
    if not isinstance(payload, list):
        raise SourceError(f"{bench.key}: leaderboard response is not a list")
    out: list[RawScore] = []
    seen: set[tuple[str, str | None]] = set()
    for i, entry in enumerate(payload):
        if not isinstance(entry, dict):
            raise SourceError(f"{bench.key}: entry {i} is not an object")
        model_id, value = entry.get("modelId"), entry.get("value")
        if not isinstance(model_id, str) or not model_id:
            raise SourceError(f"{bench.key}: entry {i} has no modelId")
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise SourceError(f"{bench.key}: entry {i} has a non-finite or missing value")
        task = entry.get("task_id")
        if bench.task_id is not None and task != bench.task_id:
            continue
        if (model_id, task) in seen:
            raise SourceError(f"{bench.key}: duplicate row for {model_id}")
        seen.add((model_id, task))
        verified = entry.get("verified")
        status = "verified" if verified is True else "unverified"
        src = entry.get("source")
        url = src.get("url") if isinstance(src, dict) else None
        out.append(RawScore(
            source="huggingface", source_record_id=f"{bench.dataset_id}:{model_id}:{task or ''}",
            source_revision=revision, fetched_at=fetched_at, model_id=model_id,
            benchmark_key=bench.key, source_dataset_id=bench.dataset_id, task_id=task,
            metric=bench.metric, raw_value=float(value), raw_unit=bench.scale,
            evaluation_date=entry.get("date"), verification_status=status,
            evaluation_protocol=bench.protocol,
            result_url=url if isinstance(url, str) and url.startswith("https://") else None,
        ))
    if not out:
        raise SourceError(f"{bench.key}: no results returned where results are expected")
    return out


def fetch(
    bench: Benchmark, source_cfg: dict[str, Any], fetched_at: str, token: str | None,
    get: Callable[..., Any] = http_get_json,
) -> tuple[str, list[RawScore]]:
    base = source_cfg.get("base_url", "https://huggingface.co").rstrip("/")
    path = urllib.parse.quote(bench.dataset_id, safe="/")
    headers = {"Authorization": f"Bearer {token}"} if token else None
    payload = get(f"{base}/api/datasets/{path}/leaderboard", headers=headers)
    # The API exposes no revision; the fetch time identifies the observation.
    return fetched_at, parse_leaderboard(payload, bench, fetched_at, fetched_at, base)
