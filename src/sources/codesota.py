"""CodeSOTA registry adapter (CC BY 4.0, attribute CodeSOTA and the result's source).

All registry files are fetched from one commit SHA resolved at the start of the run.
Schema (checked against kwikiel/codesota.com registry/, default branch master):
  datasets.json          list of {id, ...}
  models.json            list of {id, name, ...}
  benchmark_results.json list of {id, model, dataset, metric, value, source, sourceUrl,
                         accessDate, verified, ...}   (model/dataset are foreign keys)
"""
from __future__ import annotations

import math
from typing import Any, Callable

from ..config import Benchmark
from .base import Cache, RawScore, SourceError, http_get_json

FILES = ("datasets", "models", "benchmark_results")


def _index(rows: Any, name: str) -> dict[str, dict]:
    if not isinstance(rows, list):
        raise SourceError(f"codesota {name}.json is not a list")
    index = {}
    for row in rows:
        if not isinstance(row, dict) or "id" not in row:
            raise SourceError(f"codesota {name}.json has a row without an id")
        index[str(row["id"])] = row
    return index


def resolve_revision(
    cfg: dict[str, Any], get: Callable[..., Any] = http_get_json, token: str | None = None
) -> str:
    url = f"https://api.github.com/repos/{cfg['registry_repo']}/commits/{cfg['registry_ref']}"
    if token:
        data = get(url, headers={"Authorization": "Bearer " + token})
    else:
        data = get(url)
    sha = data.get("sha") if isinstance(data, dict) else None
    if not isinstance(sha, str) or len(sha) != 40:
        raise SourceError("could not resolve CodeSOTA registry commit SHA")
    return sha


def fetch_registry(
    cfg: dict[str, Any], get: Callable[..., Any] = http_get_json, cache: Cache | None = None,
    token: str | None = None,
) -> tuple[str, dict]:
    sha = resolve_revision(cfg, get, token)
    base = f"https://raw.githubusercontent.com/{cfg['registry_repo']}/{sha}/{cfg['registry_path']}"

    def load(name: str) -> Any:
        fetch = lambda: get(f"{base}/{name}.json")  # noqa: E731
        # Files are read at an immutable commit SHA, so the SHA is part of the key.
        return cache.get_or_fetch(("codesota", sha, name), fetch) if cache else fetch()

    return sha, {name: load(name) for name in FILES}


def parse_registry(
    registry: dict, benches: list[Benchmark], sha: str, fetched_at: str, cfg: dict[str, Any]
) -> list[RawScore]:
    datasets = _index(registry["datasets"], "datasets")
    models = _index(registry["models"], "models")
    results = registry["benchmark_results"]
    if not isinstance(results, list):
        raise SourceError("codesota benchmark_results.json is not a list")
    base = f"https://github.com/{cfg['registry_repo']}/blob/{sha}/{cfg['registry_path']}/benchmark_results.json"
    out: list[RawScore] = []
    for bench in benches:
        if bench.dataset_id not in datasets:
            raise SourceError(f"{bench.key}: dataset {bench.dataset_id!r} not in registry")
        seen: set[str] = set()
        for row in results:
            if not isinstance(row, dict):
                raise SourceError("codesota result row is not an object")
            if str(row.get("dataset")) != bench.dataset_id or row.get("metric") != bench.metric:
                continue
            value, model = row.get("value"), models.get(str(row.get("model")))
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise SourceError(f"{bench.key}: result {row.get('id')} has an invalid value")
            if model is None or not isinstance(model.get("name"), str):
                raise SourceError(f"{bench.key}: result {row.get('id')} references an unknown model")
            if str(model["id"]) in seen:
                raise SourceError(f"{bench.key}: duplicate result for model {model['id']}")
            seen.add(str(model["id"]))
            out.append(RawScore(
                source="codesota", source_record_id=str(row.get("id")), source_revision=sha,
                fetched_at=fetched_at, model_id=model["name"], benchmark_key=bench.key,
                source_dataset_id=bench.dataset_id, task_id=bench.task_id, metric=bench.metric,
                raw_value=float(value), raw_unit=bench.scale, evaluation_date=None,  # accessDate is retrieval time, not evaluation time
                verification_status="verified" if row.get("verified") is True else "unverified",
                evaluation_protocol=bench.protocol,
                result_url=row["sourceUrl"] if str(row.get("sourceUrl", "")).startswith("https://") else base,
            ))
        if not seen:
            raise SourceError(f"{bench.key}: no results returned where results are expected")
    return out
