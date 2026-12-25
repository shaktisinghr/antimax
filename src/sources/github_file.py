"""Structured JSON/JSONL/CSV/YAML results file published in a benchmark maintainer's GitHub repository.

The configured ref is resolved to a commit SHA once per benchmark per run and the file is read
from raw.githubusercontent.com at that SHA, so every observation is tied to an immutable
revision. Only documented structured files are read (never rendered HTML). Rows are produced by
the benchmark maintainer's own harness, so they are recorded as verified.
"""
from __future__ import annotations

import datetime as dt
import json
import math
import re
import urllib.parse
from typing import Any, Callable

import yaml

from ..config import Benchmark
from .base import Cache, RawScore, SourceError, http_get_json, http_get_text
from .export import _rows

_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def resolve_revision(
    bench: Benchmark, get: Callable[..., Any] = http_get_json, token: str | None = None
) -> str:
    url = f"https://api.github.com/repos/{bench.repo}/commits/{urllib.parse.quote(bench.ref or 'main', safe='')}"
    data = get(url, headers={"Authorization": "Bearer " + token}) if token else get(url)
    sha = data.get("sha") if isinstance(data, dict) else None
    if not isinstance(sha, str) or len(sha) != 40:
        raise SourceError(f"{bench.key}: could not resolve commit SHA for {bench.repo}@{bench.ref}")
    return sha


def field(row: Any, path: str) -> Any:
    for part in path.split("."):
        row = row.get(part) if isinstance(row, dict) else None
    return row


def iso_date(value: Any) -> str | None:
    if isinstance(value, (dt.date, dt.datetime)):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, str):
        m = _ISO_DATE.match(value.strip())
        if m:
            return m.group(0)
    return None


def load_rows(text: str, bench: Benchmark, fmt: str | None = None) -> list[Any]:
    actual_fmt = fmt or bench.export_format or ""
    model_field, value_field = bench.model_field or "model_id", bench.value_field or "value"
    if actual_fmt == "jsonl":
        rows: list[Any] = []
        for idx, line in enumerate(text.splitlines()):
            s = line.strip()
            if not s:
                continue
            try:
                rows.append(json.loads(s))
            except json.JSONDecodeError as e:
                raise SourceError(f"{bench.key}: invalid JSONL on line {idx + 1}") from e
        return rows
    if actual_fmt == "yaml":
        try:
            doc = yaml.safe_load(text)
        except yaml.YAMLError as e:
            raise SourceError(f"{bench.key}: invalid YAML file") from e
        rows = field(doc, bench.rows_field) if bench.rows_field else doc
        if not isinstance(rows, list):
            raise SourceError(f"{bench.key}: YAML file does not contain a list of rows")
        return rows
    if actual_fmt == "json" and bench.rows_field:
        try:
            doc = json.loads(text)
        except json.JSONDecodeError as e:
            raise SourceError(f"{bench.key}: invalid JSON file") from e
        rows = field(doc, bench.rows_field)
        if not isinstance(rows, list):
            raise SourceError(f"{bench.key}: {bench.rows_field} is not a list")
        return rows
    return _rows(text, actual_fmt, bench.key, (model_field, value_field))


def parse_rows(
    rows: list[Any], bench: Benchmark, source: str, revision: str, fetched_at: str, page: str,
) -> list[RawScore]:
    """Validate maintainer-published rows; `row_filter` keeps only rows the maintainer marks as in scope."""
    model_field, value_field = bench.model_field or "model_id", bench.value_field or "value"
    out: list[RawScore] = []
    seen: dict[str, int] = {}
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            raise SourceError(f"{bench.key}: row {i} is not an object")
        if any(_text(field(row, k)) != _text(v) for k, v in bench.row_filter):
            continue
        model_id, raw_value = field(row, model_field), field(row, value_field)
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
        eval_date = iso_date(field(row, bench.date_field)) if bench.date_field else None
        # Same-name rows are kept with distinct record IDs; scoring decides (exact matching fails
        # on the conflict, normalized matching keeps the best variant).
        seen[model_id] = seen.get(model_id, 0) + 1
        record = f"{bench.repo}:{bench.path}:{model_id}" + (f"#{seen[model_id]}" if seen[model_id] > 1 else "")
        out.append(RawScore(
            source=source, source_record_id=record,
            source_revision=revision, fetched_at=fetched_at, model_id=model_id,
            benchmark_key=bench.key, source_dataset_id=bench.dataset_id, task_id=bench.task_id,
            metric=bench.metric, raw_value=value, raw_unit=bench.scale, evaluation_date=eval_date,
            verification_status="verified", evaluation_protocol=bench.protocol, result_url=page,
        ))
    if not out:
        raise SourceError(f"{bench.key}: no results returned where results are expected")
    return out


def _text(value: Any) -> str:
    # CSV cells are strings; compare filters on a normalized text form so `true` matches "True".
    return str(value).strip().lower()


def parse(text: str, bench: Benchmark, sha: str, fetched_at: str) -> list[RawScore]:
    page = f"https://github.com/{bench.repo}/blob/{sha}/{bench.path}"
    return parse_rows(load_rows(text, bench), bench, "github", sha, fetched_at, page)


def _accept_for(fmt: str | None) -> str:
    if fmt in ("json", "jsonl"):
        return "application/json"
    if fmt == "csv":
        return "text/csv"
    return "text/plain"


def fetch(
    bench: Benchmark, fetched_at: str, token: str | None = None,
    get_json: Callable[..., Any] = http_get_json, get_text: Callable[..., str] = http_get_text,
    cache: Cache | None = None,
) -> tuple[str, list[RawScore]]:
    sha = resolve_revision(bench, get_json, token)
    url = f"https://raw.githubusercontent.com/{bench.repo}/{sha}/{urllib.parse.quote(bench.path or '')}"
    accept = _accept_for(bench.export_format)
    load = lambda: get_text(url, accept=accept)  # noqa: E731
    text = cache.get_or_fetch(("github", bench.repo or "", sha, bench.path or ""), load) if cache else load()
    return sha, parse(text, bench, sha, fetched_at)
