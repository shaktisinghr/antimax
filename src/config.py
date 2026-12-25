"""Load and validate config.yaml. Invalid configuration fails closed."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import yaml

KNOWN_SOURCES = {"huggingface", "codesota", "export", "github", "hf_results", "hf_file"}
FILE_SOURCES = {"github", "hf_file"}
HF_REPO_TYPES = {"dataset", "space"}
MODEL_MATCHING = {"exact", "normalized"}
# alpha: comparability epochs and version breaks are computed but not recorded; stable tracks them.
RELEASE_STAGES = {"alpha", "stable"}
REPO_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*/[A-Za-z0-9._-]+")
REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]*")
FIELD_PATH = re.compile(r"[A-Za-z0-9_-]+(\.[A-Za-z0-9_-]+)*")
EXPORT_FORMATS = {"json", "jsonl", "csv", "zip"}
GITHUB_FILE_FORMATS = {"json", "jsonl", "csv", "yaml"}
HF_FILE_FORMATS = GITHUB_FILE_FORMATS | {"parquet"}
ZIP_MEMBER_EXTS = (".csv", ".json", ".jsonl")
SCALES = {"fraction", "percent", "bounded", "relative"}
DIRECTIONS = {"higher_is_better", "lower_is_better"}
WEIGHT_TOLERANCE = 1e-6
DEFAULT_RETENTION_DAYS = 730
DEFAULT_MIN_WATCHLIST_BENCHMARKS = 1


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class Benchmark:
    key: str
    use_case: str
    name: str
    enabled: bool
    source: str
    dataset_id: str
    task_id: str | None
    metric: str
    weight: float
    scale: str
    direction: str
    min: float | None
    max: float | None
    require_verified: bool
    protocol: str | None
    docs_url: str | None
    deprecated: bool = False
    replaced_by: str | None = None
    export_url: str | None = None
    export_format: str | None = None
    artifact_version: str | None = None
    repo: str | None = None
    ref: str | None = None
    path: str | None = None
    model_field: str | None = None
    value_field: str | None = None
    subcategory: str | None = None
    repo_type: str | None = None
    rows_field: str | None = None
    row_filter: tuple[tuple[str, Any], ...] = ()
    license: str | None = None
    date_field: str | None = None
    archive_member: str | None = None


@dataclass(frozen=True)
class Config:
    raw: dict[str, Any]
    missing_score_penalty: float
    minimum_weighted_coverage: float
    sources: dict[str, dict[str, Any]]
    use_cases: dict[str, dict[str, Any]]
    benchmarks: dict[str, Benchmark]
    aliases: dict[str, str]
    model_matching: str = "exact"
    retention_days: int = DEFAULT_RETENTION_DAYS
    min_watchlist_benchmarks: int = DEFAULT_MIN_WATCHLIST_BENCHMARKS
    release_stage: str = "stable"

    def enabled_benchmarks(self, use_case: str | None = None) -> list[Benchmark]:
        return [
            b for b in self.benchmarks.values()
            if b.enabled and (use_case is None or b.use_case == use_case)
        ]


def _number(value: Any, what: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ConfigError(f"{what} must be a finite number")
    return float(value)


def _positive_int(value: Any, what: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ConfigError(f"{what} must be a positive integer")
    return value


def _https(url: Any, what: str) -> str:
    if not isinstance(url, str) or not url.startswith("https://"):
        raise ConfigError(f"{what} must be an https URL")
    return url


def _relative_file(path: Any, what: str) -> str:
    if (not isinstance(path, str) or not path or path.startswith("/")
            or "\\" in path or ".." in path.split("/") or path.endswith((".html", ".htm"))):
        raise ConfigError(f"{what} must be a relative structured file path")
    return path


def _build_aliases(raw: dict[str, list[str]] | None) -> dict[str, str]:
    aliases: dict[str, str] = {}
    for canonical, names in (raw or {}).items():
        for name in [canonical, *names]:
            if aliases.setdefault(name, canonical) != canonical:
                raise ConfigError(f"alias {name!r} maps to multiple canonical models")
    return aliases


def parse_config(raw: dict[str, Any]) -> Config:
    system = raw.get("system") or {}
    penalty = _number(system.get("missing_score_penalty", 0), "missing_score_penalty")
    if not 0 <= penalty <= 100:
        raise ConfigError("missing_score_penalty must be within 0-100")
    coverage = _number(system.get("minimum_weighted_coverage", 0), "minimum_weighted_coverage")
    if not 0 <= coverage <= 1:
        raise ConfigError("minimum_weighted_coverage must be within 0-1")
    matching = system.get("model_matching", "exact")
    if matching not in MODEL_MATCHING:
        raise ConfigError(f"model_matching must be one of {sorted(MODEL_MATCHING)}")
    release_stage = system.get("release_stage", "stable")
    if release_stage not in RELEASE_STAGES:
        raise ConfigError(f"release_stage must be one of {sorted(RELEASE_STAGES)}")
    retention_days = _positive_int(system.get("retention_days", DEFAULT_RETENTION_DAYS), "retention_days")
    min_watchlist = _positive_int(
        system.get("min_watchlist_benchmarks", DEFAULT_MIN_WATCHLIST_BENCHMARKS),
        "min_watchlist_benchmarks",
    )

    sources = raw.get("sources") or {}
    for name, src in sources.items():
        if name not in KNOWN_SOURCES:
            raise ConfigError(f"unknown source {name!r}")
        hosts = src.get("allowed_hosts", [])
        if not isinstance(hosts, list) or not all(isinstance(h, str) and h for h in hosts):
            raise ConfigError(f"sources.{name}.allowed_hosts must be a list of host names")
        for field in ("base_url", "registry_url"):
            if field in src:
                _https(src[field], f"sources.{name}.{field}")

    use_cases = raw.get("use_cases") or {}
    benchmarks: dict[str, Benchmark] = {}
    for uc_key, uc in use_cases.items():
        subs = uc.get("subcategories") or {}
        if not isinstance(subs, dict):
            raise ConfigError(f"use case {uc_key!r}: subcategories must be a mapping")
        for key, b in (uc.get("benchmarks") or {}).items():
            if key in benchmarks:
                raise ConfigError(f"duplicate benchmark key {key!r}")
            benchmarks[key] = _parse_benchmark(key, uc_key, b, sources)
            sub = benchmarks[key].subcategory
            if sub is not None and sub not in subs:
                raise ConfigError(f"benchmark {key!r}: subcategory {sub!r} is not declared in use case {uc_key!r}")
            if subs and sub is None:
                raise ConfigError(f"benchmark {key!r}: use case {uc_key!r} declares subcategories; set one")

    for b in benchmarks.values():
        if b.replaced_by is not None and b.replaced_by not in benchmarks:
            raise ConfigError(f"benchmark {b.key!r}: replaced_by {b.replaced_by!r} is not a known benchmark")

    for uc_key in use_cases:
        enabled = [b for b in benchmarks.values() if b.use_case == uc_key and b.enabled]
        if enabled and abs(sum(b.weight for b in enabled) - 1) > WEIGHT_TOLERANCE:
            raise ConfigError(f"enabled weights for use case {uc_key!r} must sum to 1")

    return Config(
        raw=raw,
        missing_score_penalty=penalty,
        minimum_weighted_coverage=coverage,
        sources=sources,
        use_cases=use_cases,
        benchmarks=benchmarks,
        aliases=_build_aliases(raw.get("model_aliases")),
        model_matching=matching,
        retention_days=retention_days,
        min_watchlist_benchmarks=min_watchlist,
        release_stage=release_stage,
    )


def _parse_row_filter(raw_filters: Any, where: str) -> tuple[tuple[str, Any], ...]:
    filters = raw_filters or {}
    if not isinstance(filters, dict) or not all(
            isinstance(k, str) and FIELD_PATH.fullmatch(k) and isinstance(v, (str, int, float, bool))
            for k, v in filters.items()):
        raise ConfigError(f"{where}: row_filter must map field paths to scalar values")
    return tuple(sorted(filters.items()))


def _parse_benchmark(key: str, use_case: str, b: dict[str, Any], sources: dict) -> Benchmark:
    where = f"benchmark {key!r}"
    source = b.get("source")
    if source not in KNOWN_SOURCES:
        raise ConfigError(f"{where}: unknown source {source!r}")
    enabled = b.get("enabled", False)
    if not isinstance(enabled, bool):
        raise ConfigError(f"{where}: enabled must be a boolean")
    weight = _number(b.get("weight"), f"{where}: weight")
    if not 0 < weight <= 1:
        raise ConfigError(f"{where}: weight must be within (0, 1]")
    for field in ("dataset_id", "metric"):
        if not b.get(field) or not isinstance(b[field], str):
            raise ConfigError(f"{where}: {field} is required")
    score = b.get("score") or {}
    scale, direction = score.get("scale"), score.get("direction")
    if scale not in SCALES:
        raise ConfigError(f"{where}: score.scale must be one of {sorted(SCALES)}")
    if direction not in DIRECTIONS:
        raise ConfigError(f"{where}: score.direction must be one of {sorted(DIRECTIONS)}")
    lo = hi = None
    if scale == "bounded":
        lo = _number(score.get("min"), f"{where}: score.min")
        hi = _number(score.get("max"), f"{where}: score.max")
        if hi <= lo:
            raise ConfigError(f"{where}: score.max must exceed score.min")
    elif direction == "lower_is_better":
        raise ConfigError(f"{where}: lower_is_better requires scale 'bounded'")
    if scale == "relative" and source not in FILE_SOURCES:
        raise ConfigError(f"{where}: scale 'relative' needs a whole-leaderboard file source")
    if b.get("docs_url") is not None:
        _https(b["docs_url"], f"{where}: docs_url")
    license_name = b.get("license")
    if license_name is not None and (not isinstance(license_name, str) or not license_name.strip()):
        raise ConfigError(f"{where}: license must be a non-empty string")
    deprecated = b.get("deprecated", False)
    replaced_by = b.get("replaced_by")
    if not isinstance(deprecated, bool):
        raise ConfigError(f"{where}: deprecated must be a boolean")
    if replaced_by is not None and not isinstance(replaced_by, str):
        raise ConfigError(f"{where}: replaced_by must be a benchmark key")

    export_url = export_format = artifact_version = archive_member = None
    repo = ref = path = model_field = value_field = date_field = repo_type = rows_field = None
    row_filter: tuple[tuple[str, Any], ...] = ()

    if source == "export":
        export_url = _https(b.get("export_url"), f"{where}: export_url")
        allowed = (sources.get("export") or {}).get("allowed_hosts", [])
        if urlsplit(export_url).hostname not in allowed:
            raise ConfigError(f"{where}: export_url host is not in sources.export.allowed_hosts")
        export_format = b.get("export_format")
        if export_format not in EXPORT_FORMATS:
            raise ConfigError(f"{where}: export_format must be one of {sorted(EXPORT_FORMATS)}")
        artifact_version = b.get("artifact_version")
        if not isinstance(artifact_version, str) or not artifact_version:
            raise ConfigError(f"{where}: artifact_version (commit/tag/version) is required")
        archive_member = b.get("archive_member")
        if export_format == "zip":
            archive_member = _relative_file(archive_member, f"{where}: archive_member")
            if not archive_member.lower().endswith(ZIP_MEMBER_EXTS):
                raise ConfigError(f"{where}: archive_member must end with one of {ZIP_MEMBER_EXTS}")
        elif archive_member is not None:
            raise ConfigError(f"{where}: archive_member is only valid for export_format 'zip'")
        model_field = b.get("model_field", "model_id")
        value_field = b.get("value_field", "value")
        date_field = b.get("date_field")
        rows_field = b.get("rows_field")
        effective_fmt = (
            archive_member.rsplit(".", 1)[-1].lower() if export_format == "zip" and archive_member else export_format
        )
        if rows_field is not None and (effective_fmt != "json" or not isinstance(rows_field, str)
                                       or not FIELD_PATH.fullmatch(rows_field)):
            raise ConfigError(f"{where}: rows_field must be a field path into a JSON file")
        row_filter = _parse_row_filter(b.get("row_filter"), where)

    if source in FILE_SOURCES:
        repo, ref = b.get("repo"), b.get("ref", "main")
        if not isinstance(repo, str) or not REPO_ID.fullmatch(repo):
            raise ConfigError(f"{where}: repo must be 'owner/name'")
        if not isinstance(ref, str) or not REF.fullmatch(ref) or ".." in ref:
            raise ConfigError(f"{where}: ref must be a branch, tag, or commit")
        path = _relative_file(b.get("path"), f"{where}: path")
        export_format = b.get("export_format")
        formats = HF_FILE_FORMATS if source == "hf_file" else GITHUB_FILE_FORMATS
        if export_format not in formats:
            raise ConfigError(f"{where}: export_format must be one of {sorted(formats)}")
        model_field = b.get("model_field", "model_id")
        date_field = b.get("date_field")
        rows_field = b.get("rows_field")
        if rows_field is not None and (export_format not in ("json", "yaml") or not isinstance(rows_field, str)
                                       or not FIELD_PATH.fullmatch(rows_field)):
            raise ConfigError(f"{where}: rows_field must be a field path into a JSON or YAML file")
        row_filter = _parse_row_filter(b.get("row_filter"), where)

    if source == "hf_file":
        repo_type = b.get("repo_type", "dataset")
        if repo_type not in HF_REPO_TYPES:
            raise ConfigError(f"{where}: repo_type must be one of {sorted(HF_REPO_TYPES)}")
    if source == "hf_results" and not REPO_ID.fullmatch(b["dataset_id"]):
        raise ConfigError(f"{where}: dataset_id must be 'owner/name'")
    if source in ("github", "hf_results", "hf_file", "export"):
        if value_field is None:
            value_field = b.get("value_field", "value")
        for name, value in (("model_field", model_field), ("value_field", value_field), ("date_field", date_field)):
            if value is not None and (not isinstance(value, str) or not FIELD_PATH.fullmatch(value)):
                raise ConfigError(f"{where}: {name} must be a field name or dotted path")
    if deprecated and enabled:
        raise ConfigError(f"{where}: deprecated benchmarks must be disabled")
    if enabled and not sources.get(source, {}).get("enabled", False):
        raise ConfigError(f"{where}: source {source!r} is not enabled")
    return Benchmark(
        key=key, use_case=use_case, name=b.get("name", key), enabled=enabled, source=source,
        dataset_id=b["dataset_id"], task_id=b.get("task_id"), metric=b["metric"],
        weight=weight, scale=scale, direction=direction, min=lo, max=hi,
        require_verified=bool(b.get("require_verified", False)),
        protocol=b.get("protocol"), docs_url=b.get("docs_url"),
        deprecated=deprecated, replaced_by=replaced_by,
        export_url=export_url, export_format=export_format, artifact_version=artifact_version,
        repo=repo, ref=ref, path=path, model_field=model_field, value_field=value_field,
        subcategory=_subcategory(b.get("subcategory"), where), repo_type=repo_type,
        rows_field=rows_field, row_filter=row_filter,
        license=license_name.strip() if isinstance(license_name, str) else None,
        date_field=date_field, archive_member=archive_member,
    )


def _subcategory(value: Any, where: str) -> str | None:
    if value is not None and (not isinstance(value, str) or not value):
        raise ConfigError(f"{where}: subcategory must be a non-empty string")
    return value


def load_config(path: str | Path) -> Config:
    with open(path, encoding="utf-8") as f:
        raw = yaml.safe_load(f)
    if not isinstance(raw, dict):
        raise ConfigError("config must be a mapping")
    return parse_config(raw)
