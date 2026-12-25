"""Allowlisted structured benchmark export adapter (JSON, JSONL, CSV, or ZIP member; never HTML).

Documented schema: one row per model with `model_id` (or `model_field`) and numeric `value`
(or `value_field`), plus optional `verified`, `source_url`, `evaluation_date` (or `date_field`),
and `row_filter`. The artifact version is declared in config, so the source revision is explicit
rather than a moving URL.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
import math
import re
import zipfile
from typing import Any, Callable
from urllib.parse import urlsplit

from ..config import Benchmark
from .base import MAX_BYTES, Cache, RawScore, SourceError, http_get_bytes, http_get_text

REQUIRED = ("model_id", "value")
_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def _field(row: Any, path: str) -> Any:
    for part in path.split("."):
        row = row.get(part) if isinstance(row, dict) else None
    return row


def _iso_date(value: Any) -> str | None:
    if isinstance(value, (dt.date, dt.datetime)):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, str):
        m = _ISO_DATE.match(value.strip())
        if m:
            return m.group(0)
    return None


def _rows(text: str, fmt: str, key: str, required: tuple[str, ...] = REQUIRED,
          rows_field: str | None = None) -> list[dict]:
    if fmt == "json":
        try:
            doc = json.loads(text)
        except json.JSONDecodeError as e:
            raise SourceError(f"{key}: invalid JSON export") from e
        rows = _field(doc, rows_field) if rows_field else doc
        if not isinstance(rows, list):
            raise SourceError(f"{key}: JSON export is not a list")
        return rows
    if fmt == "jsonl":
        out: list[dict] = []
        for idx, line in enumerate(text.splitlines()):
            s = line.strip()
            if not s:
                continue
            try:
                out.append(json.loads(s))
            except json.JSONDecodeError as e:
                raise SourceError(f"{key}: invalid JSONL export on line {idx + 1}") from e
        return out
    reader = csv.DictReader(io.StringIO(text))
    missing = [c for c in required if c not in (reader.fieldnames or [])]
    if missing:
        raise SourceError(f"{key}: CSV export is missing columns {missing}")
    try:
        return list(reader)
    except csv.Error as e:
        raise SourceError(f"{key}: malformed CSV export") from e


def extract_zip_member(body: bytes, member: str, key: str) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(body)) as zf:
            try:
                info = zf.getinfo(member)
            except KeyError as e:
                raise SourceError(f"{key}: ZIP export missing member {member!r}") from e
            if info.file_size > MAX_BYTES:
                raise SourceError(f"{key}: ZIP member {member!r} exceeds size limit")
            raw = zf.read(info)
    except zipfile.BadZipFile as e:
        raise SourceError(f"{key}: invalid ZIP export") from e
    if len(raw) > MAX_BYTES:
        raise SourceError(f"{key}: ZIP member {member!r} exceeds size limit")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as e:
        raise SourceError(f"{key}: ZIP member {member!r} is not UTF-8") from e


def _verified(value: Any) -> str:
    return "verified" if value is True or str(value).strip().lower() == "true" else "unverified"


def _text(value: Any) -> str:
    return str(value).strip().lower()


def parse_export(text: str, bench: Benchmark, fetched_at: str, fmt: str | None = None) -> list[RawScore]:
    actual_fmt = fmt or bench.export_format or ""
    model_field = bench.model_field or "model_id"
    value_field = bench.value_field or "value"
    date_field = bench.date_field or "evaluation_date"
    rows = _rows(text, actual_fmt, bench.key, (model_field, value_field), rows_field=bench.rows_field)
    out: list[RawScore] = []
    seen: set[str] = set()
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            raise SourceError(f"{bench.key}: row {i} is not an object")
        if any(_text(_field(row, k)) != _text(v) for k, v in bench.row_filter):
            continue
        model_id, raw_value = _field(row, model_field), _field(row, value_field)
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
        url = row.get("source_url")
        raw_date = _field(row, date_field)
        eval_date = _iso_date(raw_date) or (raw_date if isinstance(raw_date, str) and raw_date else None)
        out.append(RawScore(
            source="export", source_record_id=f"{bench.key}:{model_id}",
            source_revision=bench.artifact_version or "", fetched_at=fetched_at,
            model_id=model_id, benchmark_key=bench.key, source_dataset_id=bench.dataset_id,
            task_id=bench.task_id, metric=bench.metric, raw_value=value, raw_unit=bench.scale,
            evaluation_date=eval_date,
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
    get_bytes: Callable[..., bytes] = http_get_bytes,
) -> tuple[str, list[RawScore]]:
    url = bench.export_url or ""
    # Re-checked here so the allowlist holds even if a Benchmark is built without config parsing.
    if urlsplit(url).hostname not in source_cfg.get("allowed_hosts", []) or not url.startswith("https://"):
        raise SourceError(f"{bench.key}: export host is not allowlisted")
    if bench.export_format == "zip":
        member = bench.archive_member or ""
        member_fmt = member.rsplit(".", 1)[-1].lower()
        load_zip = lambda: extract_zip_member(get_bytes(url, accept="application/zip"), member, bench.key)  # noqa: E731
        parts = ("export", url, bench.artifact_version or "", bench.key, member)
        text = cache.get_or_fetch(parts, load_zip) if cache else load_zip()
        return bench.artifact_version or "", parse_export(text, bench, fetched_at, fmt=member_fmt)
    accept = "application/json" if bench.export_format in ("json", "jsonl") else "text/csv"
    fetch_text = lambda: get(url, accept=accept)  # noqa: E731
    parts = ("export", url, bench.artifact_version or "", bench.key)
    text = cache.get_or_fetch(parts, fetch_text) if cache else fetch_text()
    return bench.artifact_version or "", parse_export(text, bench, fetched_at)
