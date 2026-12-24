"""Structured JSON/CSV results file published in a benchmark maintainer's GitHub repository.

The configured ref is resolved to a commit SHA once per benchmark per run and the file is read
from raw.githubusercontent.com at that SHA, so every observation is tied to an immutable
revision. Only documented structured files are read (never rendered HTML). Rows are produced by
the benchmark maintainer's own harness, so they are recorded as verified.
"""
from __future__ import annotations

import math
import urllib.parse
from typing import Any, Callable

from ..config import Benchmark
from .base import Cache, RawScore, SourceError, http_get_json, http_get_text
from .export import _rows


def resolve_revision(
    bench: Benchmark, get: Callable[..., Any] = http_get_json, token: str | None = None
) -> str:
    url = f"https://api.github.com/repos/{bench.repo}/commits/{urllib.parse.quote(bench.ref or 'main', safe='')}"
    data = get(url, headers={"Authorization": "Bearer " + token}) if token else get(url)
    sha = data.get("sha") if isinstance(data, dict) else None
    if not isinstance(sha, str) or len(sha) != 40:
        raise SourceError(f"{bench.key}: could not resolve commit SHA for {bench.repo}@{bench.ref}")
    return sha


def parse(text: str, bench: Benchmark, sha: str, fetched_at: str) -> list[RawScore]:
    model_field, value_field = bench.model_field or "model_id", bench.value_field or "value"
    rows = _rows(text, bench.export_format or "", bench.key, (model_field, value_field))
    page = f"https://github.com/{bench.repo}/blob/{sha}/{bench.path}"
    out: list[RawScore] = []
    seen: set[str] = set()
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            raise SourceError(f"{bench.key}: row {i} is not an object")
        model_id, raw_value = row.get(model_field), row.get(value_field)
        if not isinstance(model_id, str) or not model_id.strip():
            raise SourceError(f"{bench.key}: row {i} has no {model_field}")
        try:
            if isinstance(raw_value, bool):
                raise ValueError
            value = float(raw_value)
        except (TypeError, ValueError):
            raise SourceError(f"{bench.key}: row {i} has a non-numeric {value_field}") from None
        if not math.isfinite(value):
            raise SourceError(f"{bench.key}: row {i} has a non-finite {value_field}")
        model_id = model_id.strip()
        if model_id in seen:
            raise SourceError(f"{bench.key}: duplicate row for {model_id}")
        seen.add(model_id)
        out.append(RawScore(
            source="github", source_record_id=f"{bench.repo}:{bench.path}:{model_id}",
            source_revision=sha, fetched_at=fetched_at, model_id=model_id,
            benchmark_key=bench.key, source_dataset_id=bench.dataset_id, task_id=bench.task_id,
            metric=bench.metric, raw_value=value, raw_unit=bench.scale, evaluation_date=None,
            verification_status="verified", evaluation_protocol=bench.protocol, result_url=page,
        ))
    if not out:
        raise SourceError(f"{bench.key}: no results returned where results are expected")
    return out


def fetch(
    bench: Benchmark, fetched_at: str, token: str | None = None,
    get_json: Callable[..., Any] = http_get_json, get_text: Callable[..., str] = http_get_text,
    cache: Cache | None = None,
) -> tuple[str, list[RawScore]]:
    sha = resolve_revision(bench, get_json, token)
    url = f"https://raw.githubusercontent.com/{bench.repo}/{sha}/{urllib.parse.quote(bench.path or '')}"
    accept = "application/json" if bench.export_format == "json" else "text/csv"
    load = lambda: get_text(url, accept=accept)  # noqa: E731
    text = cache.get_or_fetch(("github", bench.repo or "", sha, bench.path or ""), load) if cache else load()
    return sha, parse(text, bench, sha, fetched_at)
