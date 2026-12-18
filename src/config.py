"""Load and validate config.yaml. Invalid configuration fails closed."""
from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

KNOWN_SOURCES = {"huggingface", "codesota"}
SCALES = {"fraction", "percent", "bounded"}
DIRECTIONS = {"higher_is_better", "lower_is_better"}
WEIGHT_TOLERANCE = 1e-6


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


@dataclass(frozen=True)
class Config:
    raw: dict[str, Any]
    missing_score_penalty: float
    minimum_weighted_coverage: float
    sources: dict[str, dict[str, Any]]
    use_cases: dict[str, dict[str, Any]]
    benchmarks: dict[str, Benchmark]
    aliases: dict[str, str]

    def enabled_benchmarks(self, use_case: str | None = None) -> list[Benchmark]:
        return [
            b for b in self.benchmarks.values()
            if b.enabled and (use_case is None or b.use_case == use_case)
        ]


def _number(value: Any, what: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ConfigError(f"{what} must be a finite number")
    return float(value)


def _https(url: Any, what: str) -> str:
    if not isinstance(url, str) or not url.startswith("https://"):
        raise ConfigError(f"{what} must be an https URL")
    return url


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

    sources = raw.get("sources") or {}
    for name, src in sources.items():
        if name not in KNOWN_SOURCES:
            raise ConfigError(f"unknown source {name!r}")
        if "base_url" in src:
            _https(src["base_url"], f"sources.{name}.base_url")

    use_cases = raw.get("use_cases") or {}
    benchmarks: dict[str, Benchmark] = {}
    for uc_key, uc in use_cases.items():
        for key, b in (uc.get("benchmarks") or {}).items():
            if key in benchmarks:
                raise ConfigError(f"duplicate benchmark key {key!r}")
            benchmarks[key] = _parse_benchmark(key, uc_key, b, sources)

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
    )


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
    if b.get("docs_url") is not None:
        _https(b["docs_url"], f"{where}: docs_url")
    if enabled and not sources.get(source, {}).get("enabled", False):
        raise ConfigError(f"{where}: source {source!r} is not enabled")
    return Benchmark(
        key=key, use_case=use_case, name=b.get("name", key), enabled=enabled, source=source,
        dataset_id=b["dataset_id"], task_id=b.get("task_id"), metric=b["metric"],
        weight=weight, scale=scale, direction=direction, min=lo, max=hi,
        require_verified=bool(b.get("require_verified", False)),
        protocol=b.get("protocol"), docs_url=b.get("docs_url"),
    )


def load_config(path: str | Path) -> Config:
    with open(path, encoding="utf-8") as f:
        raw = yaml.safe_load(f)
    if not isinstance(raw, dict):
        raise ConfigError("config must be a mapping")
    return parse_config(raw)
