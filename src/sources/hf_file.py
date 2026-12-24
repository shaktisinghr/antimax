"""Structured JSON/CSV/Parquet results file in a Hugging Face dataset or Space repository.

The repo is pinned to the commit SHA reported by the Hub at the start of the run and the file is
read from that SHA. Rows come from the benchmark maintainer's own published leaderboard file, so
they are recorded as verified; `row_filter` drops rows the maintainer marks as out of scope.
"""
from __future__ import annotations

import io
import re
import urllib.parse
from typing import Any, Callable

from ..config import Benchmark
from .base import Cache, RawScore, SourceError, http_get_bytes, http_get_json, http_get_text
from .github_file import load_rows, parse_rows


def _api(bench: Benchmark, base: str) -> str:
    kind = "spaces" if bench.repo_type == "space" else "datasets"
    return f"{base}/api/{kind}/{bench.repo}/revision/{urllib.parse.quote(bench.ref or 'main', safe='')}"


def _file_url(bench: Benchmark, base: str, sha: str, view: str) -> str:
    prefix = "spaces/" if bench.repo_type == "space" else "datasets/"
    return f"{base}/{prefix}{bench.repo}/{view}/{sha}/{urllib.parse.quote(bench.path or '')}"


def resolve_revision(bench: Benchmark, base: str, headers: dict | None, get: Callable[..., Any]) -> str:
    info = get(_api(bench, base), headers=headers)
    sha = info.get("sha") if isinstance(info, dict) else None
    if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise SourceError(f"{bench.key}: could not resolve revision for {bench.repo}@{bench.ref}")
    return sha


def load_parquet(body: bytes, bench: Benchmark) -> list[dict[str, Any]]:
    try:
        import pyarrow.parquet as pq
    except ImportError as e:  # pragma: no cover - dependency is pinned in requirements.txt
        raise SourceError(f"{bench.key}: pyarrow is required for Parquet files") from e
    try:
        rows = pq.read_table(io.BytesIO(body)).to_pylist()
    except Exception as e:  # pyarrow raises several unrelated error types for corrupt files
        raise SourceError(f"{bench.key}: invalid Parquet file") from e
    # Keep only JSON-native values so parsed rows can be cached and compared deterministically.
    return [{k: v if v is None or isinstance(v, (str, int, float, bool)) else str(v)
             for k, v in row.items()} for row in rows]


def fetch(
    bench: Benchmark, source_cfg: dict[str, Any], fetched_at: str, token: str | None = None,
    get_json: Callable[..., Any] = http_get_json, get_text: Callable[..., str] = http_get_text,
    cache: Cache | None = None, get_bytes: Callable[..., bytes] = http_get_bytes,
) -> tuple[str, list[RawScore]]:
    base = source_cfg.get("base_url", "https://huggingface.co").rstrip("/")
    headers = {"Authorization": f"Bearer {token}"} if token else None
    sha = resolve_revision(bench, base, headers, get_json)
    url = _file_url(bench, base, sha, "resolve")
    parts = ("hf_file", bench.repo_type or "", bench.repo or "", sha, bench.path or "")
    if bench.export_format == "parquet":
        load_pq = lambda: load_parquet(get_bytes(url, headers, accept="application/octet-stream"), bench)  # noqa: E731
        rows = cache.get_or_fetch(parts, load_pq) if cache else load_pq()
    else:
        accept = "application/json" if bench.export_format == "json" else "text/csv"
        load = lambda: get_text(url, headers, accept=accept)  # noqa: E731
        text = cache.get_or_fetch(parts, load) if cache else load()
        rows = load_rows(text, bench)
    return sha, parse_rows(rows, bench, "hf_file", sha, fetched_at, _file_url(bench, base, sha, "blob"))
