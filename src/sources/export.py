"""Allowlisted structured benchmark export adapter (JSON or CSV only; never HTML).

Documented schema: one row per model with `model_id` and numeric `value`, and optionally
`verified` (true/false), `source_url` (https), and `evaluation_date`. The artifact version
is declared in config, so the source revision is explicit rather than a moving URL.
"""
from __future__ import annotations

import csv
import io
import json
import math
from typing import Any, Callable
from urllib.parse import urlsplit

from ..config import Benchmark
from .base import Cache, RawScore, SourceError, http_get_text

REQUIRED = ("model_id", "value")


def _rows(text: str, fmt: str, key: str, required: tuple[str, ...] = REQUIRED) -> list[dict]:
    if fmt == "json":
        try:
            rows = json.loads(text)
        except json.JSONDecodeError as e:
            raise SourceError(f"{key}: invalid JSON export") from e
        if not isinstance(rows, list):
            raise SourceError(f"{key}: JSON export is not a list")
        return rows
    reader = csv.DictReader(io.StringIO(text))
    missing = [c for c in required if c not in (reader.fieldnames or [])]
    if missing:
        raise SourceError(f"{key}: CSV export is missing columns {missing}")
    try:
        return list(reader)
    except csv.Error as e:
        raise SourceError(f"{key}: malformed CSV export") from e


def _verified(value: Any) -> str:
    return "verified" if value is True or str(value).strip().lower() == "true" else "unverified"


def parse_export(text: str, bench: Benchmark, fetched_at: str) -> list[RawScore]:
    rows = _rows(text, bench.export_format or "", bench.key)
    out: list[RawScore] = []
    seen: set[str] = set()
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            raise SourceError(f"{bench.key}: row {i} is not an object")
        model_id, raw_value = row.get("model_id"), row.get("value")
        if not isinstance(model_id, str) or not model_id.strip():
            raise SourceError(f"{bench.key}: row {i} has no model_id")
        try:
            if isinstance(raw_value, bool):
                raise ValueError
            value = float(raw_value)
        except (TypeError, ValueError):
            raise SourceError(f"{bench.key}: row {i} has a non-numeric value") from None
        if not math.isfinite(value):
            raise SourceError(f"{bench.key}: row {i} has a non-finite value")
        if model_id in seen:
            raise SourceError(f"{bench.key}: duplicate row for {model_id}")
        seen.add(model_id)
        url = row.get("source_url")
        out.append(RawScore(
            source="export", source_record_id=f"{bench.key}:{model_id}",
            source_revision=bench.artifact_version or "", fetched_at=fetched_at,
            model_id=model_id, benchmark_key=bench.key, source_dataset_id=bench.dataset_id,
            task_id=bench.task_id, metric=bench.metric, raw_value=value, raw_unit=bench.scale,
            evaluation_date=row.get("evaluation_date") or None,
            verification_status=_verified(row.get("verified")),
            evaluation_protocol=bench.protocol,
            result_url=url if isinstance(url, str) and url.startswith("https://") else bench.export_url,
        ))
    if not out:
        raise SourceError(f"{bench.key}: no results returned where results are expected")
    return out


def fetch(
    bench: Benchmark, source_cfg: dict[str, Any], fetched_at: str,
    get: Callable[..., str] = http_get_text, cache: Cache | None = None,
) -> tuple[str, list[RawScore]]:
    url = bench.export_url or ""
    # Re-checked here so the allowlist holds even if a Benchmark is built without config parsing.
    if urlsplit(url).hostname not in source_cfg.get("allowed_hosts", []) or not url.startswith("https://"):
        raise SourceError(f"{bench.key}: export host is not allowlisted")
    accept = "application/json" if bench.export_format == "json" else "text/csv"
    fetch_text = lambda: get(url, accept=accept)  # noqa: E731
    parts = ("export", url, bench.artifact_version or "", bench.key)
    text = cache.get_or_fetch(parts, fetch_text) if cache else fetch_text()
    return bench.artifact_version or "", parse_export(text, bench, fetched_at)
