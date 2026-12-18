import io
import json
import urllib.error

import pytest

from src import main as app
from src import render, scoring
from src.config import ConfigError, load_config, parse_config
from src.sources import codesota, huggingface
from src.sources.base import RawScore, SourceError, http_get_json

BENCH = lambda **kw: {  # noqa: E731
    "enabled": True, "source": "huggingface", "dataset_id": "x/y", "metric": "accuracy",
    "weight": 0.5, "score": {"scale": "fraction", "direction": "higher_is_better"}, **kw,
}


def cfg(benchmarks=None, **system):
    return parse_config({
        "system": {"missing_score_penalty": 0, "minimum_weighted_coverage": 0.6, **system},
        "sources": {"huggingface": {"enabled": True}, "codesota": {"enabled": True}},
        "use_cases": {"uc": {"name": "UC", "benchmarks": benchmarks or {"a": BENCH(), "b": BENCH()}}},
        "model_aliases": {"model-1": ["Model One"]},
    })


def raw(model, bench, value, status="verified"):
    return RawScore("huggingface", f"{bench}:{model}", "rev", "now", model, bench, "x/y", None,
                    "accuracy", value, "fraction", None, status, None, "https://example.com/r")


def test_shipped_config_valid_and_all_disabled():
    c = load_config("config.yaml")
    assert not c.enabled_benchmarks()


def test_weights_must_sum_to_one():
    with pytest.raises(ConfigError):
        cfg({"a": BENCH(weight=0.5), "b": BENCH(weight=0.4)})


def test_disabled_benchmarks_do_not_count_toward_weights():
    c = cfg({"a": BENCH(weight=1.0), "b": BENCH(weight=0.3, enabled=False)})
    assert [b.key for b in c.enabled_benchmarks()] == ["a"]


def test_alias_collision_and_lower_is_better_needs_bounds():
    with pytest.raises(ConfigError):
        parse_config({"model_aliases": {"a": ["x"], "b": ["x"]}})
    with pytest.raises(ConfigError):
        cfg({"a": BENCH(weight=1, score={"scale": "fraction", "direction": "lower_is_better"})})


def test_normalization_rules():
    c = cfg({"a": BENCH(weight=1, score={"scale": "bounded", "min": 0, "max": 10, "direction": "lower_is_better"})})
    b = c.benchmarks["a"]
    assert scoring.normalize(2, b) == 80
    with pytest.raises(scoring.ScoringError):
        scoring.normalize(11, b)
    assert scoring.normalize(0.5, cfg().benchmarks["a"]) == 50


def test_fixed_denominator_and_coverage_ordering():
    c = cfg()
    out = scoring.score_run(c, [
        raw("one-hit", "a", 1.0),
        raw("Model One", "a", 0.8), raw("model-1", "b", 0.6),
    ])["uc"]
    assert [r["model"] for r in out] == ["model-1", "huggingface:one-hit"]
    assert out[0]["score"] == pytest.approx(70) and out[0]["eligible"]
    assert out[1]["score"] == pytest.approx(50) and not out[1]["eligible"]
    assert out[1]["missing"] == ["b"]


def test_conflicting_duplicates_fail():
    with pytest.raises(scoring.ScoringError):
        scoring.score_run(cfg(), [raw("Model One", "a", 0.1), raw("model-1", "a", 0.2)])


def test_require_verified_drops_unverified():
    c = cfg({"a": BENCH(weight=1, require_verified=True)})
    out = scoring.score_run(c, [raw("m", "a", 0.9, "unverified"), raw("n", "a", 0.5)])
    assert [r["model"] for r in out["uc"]] == ["huggingface:n"]


def test_hf_parse_validates_schema():
    b = cfg().benchmarks["a"]
    rows = huggingface.parse_leaderboard([{"modelId": "m", "value": 0.5, "verified": True}], b, "r", "t", "u")
    assert rows[0].verification_status == "verified"
    for bad in ([], {"a": 1}, [{"modelId": "m", "value": float("nan")}],
                [{"modelId": "m", "value": 1}, {"modelId": "m", "value": 2}]):
        with pytest.raises(SourceError):
            huggingface.parse_leaderboard(bad, b, "r", "t", "u")


def registry(**over):
    r = {
        "datasets": [{"id": "arc-challenge"}],
        "models": [{"id": "1", "name": "Model One"}],
        "benchmark_results": [{"id": "r1", "dataset_id": "arc-challenge", "model_id": "1",
                               "metric": "accuracy", "value": 80, "trust_tier": "vendor"}],
    }
    r.update(over)
    return r


def test_codesota_parse_and_failures():
    c = cfg({"a": BENCH(weight=1, source="codesota", dataset_id="arc-challenge")})
    b = c.benchmarks["a"]
    rows = codesota.parse_registry(registry(), [b], "s" * 40, "t", {"registry_repo": "o/r", "registry_path": "registry"})
    assert rows[0].model_id == "Model One" and rows[0].verification_status == "vendor"
    with pytest.raises(SourceError):
        codesota.parse_registry(registry(datasets=[]), [b], "s", "t", {"registry_repo": "o/r", "registry_path": "p"})
    with pytest.raises(SourceError):
        codesota.parse_registry(registry(benchmark_results=[]), [b], "s", "t", {"registry_repo": "o/r", "registry_path": "p"})


def test_http_retries_then_succeeds_and_gives_up():
    calls = []

    class Resp(io.BytesIO):
        def __enter__(self): return self
        def __exit__(self, *a): pass

    def flaky(req, timeout):
        calls.append(1)
        if len(calls) < 3:
            raise urllib.error.HTTPError(req.full_url, 429, "rl", {"Retry-After": "1"}, None)
        return Resp(b'{"ok": 1}')

    sleeps = []
    assert http_get_json("https://e.com", sleep=sleeps.append, opener=flaky) == {"ok": 1}
    assert len(sleeps) == 2

    def forbidden(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 404, "nf", {}, None)

    with pytest.raises(SourceError):
        http_get_json("https://e.com", sleep=sleeps.append, opener=forbidden)
    with pytest.raises(SourceError):
        http_get_json("http://e.com")


def test_render_escapes_and_matches_json(tmp_path):
    c = cfg()
    scores = scoring.score_run(c, [raw("<script>alert(1)</script>", "a", 0.9), raw("<script>alert(1)</script>", "b", 0.9)])
    meta = {"run_id": "r", "generated_at": "t", "config_hash": "h" * 64, "source_revisions": {}, "app_revision": "x"}
    snap = render.build_snapshot(c, scores, meta)
    render.write_site(snap, tmp_path)
    page = (tmp_path / "index.html").read_text()
    assert "<script>" not in page and "&lt;script&gt;" in page
    assert json.loads((tmp_path / "data" / "latest.json").read_text()) == snap


def test_failed_run_does_not_write_output(tmp_path):
    # Shipped config has no enabled benchmarks, so the refresh must fail closed.
    assert app.main(["--config", "config.yaml", "--out", str(tmp_path / "site")]) == 1
    assert not (tmp_path / "site").exists()


def test_run_with_fixture_data(tmp_path):
    cf = tmp_path / "c.yaml"
    cf.write_text(
        "sources: {huggingface: {enabled: true}}\n"
        "use_cases:\n  uc:\n    benchmarks:\n      a:\n        enabled: true\n        source: huggingface\n"
        "        dataset_id: x/y\n        metric: accuracy\n        weight: 1\n"
        "        score: {scale: fraction, direction: higher_is_better}\n")
    snap = app.run(cf, tmp_path / "site", raws_override=([raw("m", "a", 0.5)], {"huggingface:x/y": "t"}))
    assert snap["use_cases"]["uc"]["rows"][0]["score"] == 50
    assert (tmp_path / "site" / "index.html").exists()
