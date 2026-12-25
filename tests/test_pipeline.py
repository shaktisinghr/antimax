import io
import json
import re
import urllib.error
import urllib.parse
from pathlib import Path

import pytest
import yaml

from src import main as app
from src import history, render, scoring, summary
from src.config import ConfigError, load_config, parse_config
from src.models import model_key
from src.sources import codesota, export, github_file, hf_file, hf_results, huggingface
from src.sources.base import Cache, RawScore, SourceError, http_get_json, http_get_text

FIX = Path(__file__).parent / "fixtures"


def fixture(name):
    text = (FIX / name).read_text()
    return json.loads(text) if name.endswith(".json") else text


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


def raw(model, bench, value, status="verified", evaluation_date=None):
    return RawScore("huggingface", f"{bench}:{model}", "rev", "now", model, bench, "x/y", None,
                    "accuracy", value, "fraction", evaluation_date, status, None, "https://example.com/r")


def test_shipped_config_valid_and_enables_verified_mapping():
    c = load_config("config.yaml")
    b = c.enabled_benchmarks()
    assert list(c.use_cases) == ["coding", "visual", "hallucination"]
    assert c.model_matching == "normalized"
    assert c.retention_days == 730
    assert c.min_watchlist_benchmarks == 2
    assert {x.key for x in c.enabled_benchmarks("coding")} == {"arena_webdev", "arena_agent", "gamebench"}
    assert {x.key for x in c.enabled_benchmarks("visual")} == {
        "arena_text_to_image", "arena_image_edit",
        "arena_text_to_video", "arena_image_to_video", "arena_video_edit",
        "hi3deval",
    }
    assert {x.key for x in c.enabled_benchmarks("hallucination")} == {
        "vectara_hhem", "bullshit_bench", "arena_tool_hallucination"
    }
    assert all(x.protocol and x.docs_url and x.subcategory and x.license for x in b)
    for uc in c.use_cases:
        assert {x.subcategory for x in c.enabled_benchmarks(uc)} == set(c.use_cases[uc]["subcategories"])


def test_deprecation_metadata_validated():
    with pytest.raises(ConfigError):
        cfg({"a": BENCH(weight=1, deprecated=True)})
    with pytest.raises(ConfigError):
        cfg({"a": BENCH(weight=1, enabled=False, replaced_by="nope")})
    c = cfg({"a": BENCH(weight=1), "old": BENCH(enabled=False, deprecated=True, replaced_by="a")})
    assert c.benchmarks["old"].replaced_by == "a"
    with pytest.raises(ConfigError):
        parse_config({"sources": {"codesota": {"registry_url": "http://x"}}})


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
        "benchmark_results": [{"id": 1, "dataset": "arc-challenge", "model": "1",
                               "metric": "accuracy", "value": 80, "verified": True,
                               "sourceUrl": "https://example.com/e"}],
    }
    r.update(over)
    return r


def test_codesota_parse_and_failures():
    c = cfg({"a": BENCH(weight=1, source="codesota", dataset_id="arc-challenge")})
    b = c.benchmarks["a"]
    rows = codesota.parse_registry(registry(), [b], "s" * 40, "t", {"registry_repo": "o/r", "registry_path": "registry"})
    assert rows[0].model_id == "Model One" and rows[0].verification_status == "verified"
    assert rows[0].result_url == "https://example.com/e" and rows[0].evaluation_date is None
    with pytest.raises(SourceError):
        codesota.parse_registry(registry(datasets=[]), [b], "s", "t", {"registry_repo": "o/r", "registry_path": "p"})
    with pytest.raises(SourceError):
        codesota.parse_registry(registry(benchmark_results=[]), [b], "s", "t", {"registry_repo": "o/r", "registry_path": "p"})


def test_codesota_revision_lookup_supports_optional_auth():
    cfg_cs = {"registry_repo": "o/r", "registry_ref": "master"}
    sha = "a" * 40
    assert codesota.resolve_revision(cfg_cs, lambda url: {"sha": sha}) == sha
    calls = []

    def authenticated_get(url, headers):
        calls.append(headers)
        return {"sha": sha}

    assert codesota.resolve_revision(cfg_cs, authenticated_get, token="test-token") == sha
    assert calls == [{"Authorization": "Bearer " + "test-token"}]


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
    assert "<script>alert" not in page and "&lt;script&gt;alert" in page
    assert page.count("<script>") == 2   # only the site's own theme and UI scripts
    assert json.loads((tmp_path / "data" / "latest.json").read_text()) == snap


def test_failed_run_does_not_write_output(tmp_path):
    cf = tmp_path / "empty.yaml"
    cf.write_text("system: {}\n")
    assert app.main(["--config", str(cf), "--out", str(tmp_path / "site")]) == 1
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
    assert snap["meta"]["source_status"] == {"huggingface": {"status": "ok", "records": 1}}
    assert snap["meta"]["benchmark_coverage"]["a"]["models_observed"] == 1
    obs = snap["use_cases"]["uc"]["rows"][0]["observations"][0]
    assert obs["normalization_rule_id"] == "fraction/higher_is_better"
    assert obs["raw_score_ref"] == "huggingface:a:m@rev" and obs["raw_value"] == 0.5
    assert (tmp_path / "site" / "index.html").exists()


class Resp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): pass


def test_429_fixture_honors_retry_after_and_gives_up():
    fx = fixture("http_429.json")
    calls, sleeps = [], []

    def limited(req, timeout):
        calls.append(1)
        raise urllib.error.HTTPError(req.full_url, fx["status"], "rl", fx["headers"], None)

    with pytest.raises(SourceError):
        http_get_text("https://e.com", sleep=sleeps.append, opener=limited)
    assert len(calls) == 5 and len(sleeps) == 4          # bounded attempts
    assert all(d >= int(fx["headers"]["Retry-After"]) for d in sleeps)
    assert sleeps[-1] <= 121                              # delay is capped


def test_429_then_success_and_permanent_4xx_not_retried():
    fx = fixture("http_429.json")
    seq = [429, 200]
    sleeps = []

    def opener(req, timeout):
        if seq.pop(0) == 429:
            raise urllib.error.HTTPError(req.full_url, 429, "rl", fx["headers"], None)
        return Resp(b'{"ok": 1}')

    assert http_get_json("https://e.com", sleep=sleeps.append, opener=opener) == {"ok": 1}
    assert len(sleeps) == 1 and sleeps[0] >= 7

    calls = []

    def gone(req, timeout):
        calls.append(1)
        raise urllib.error.HTTPError(req.full_url, 404, "nf", {}, None)

    with pytest.raises(SourceError):
        http_get_json("https://e.com", sleep=lambda d: None, opener=gone)
    assert len(calls) == 1


def test_alias_variants_are_preserved_not_fuzzy_merged():
    rows = fixture("hf_leaderboard.json")
    c = cfg({"a": BENCH(weight=1)})
    c = parse_config({**c.raw, "model_aliases": {"gpt-4o": ["GPT-4 Omni"]}})
    raws = huggingface.parse_leaderboard(rows, c.benchmarks["a"], "r", "t", "https://huggingface.co")
    raws = [RawScore(**{**r.__dict__, "raw_value": r.raw_value / 100}) for r in raws]
    models = [r["model"] for r in scoring.score_run(c, raws)["uc"]]
    assert sorted(models) == ["gpt-4o", "huggingface:gpt-4o-2024-08-06", "huggingface:gpt-4o-mini"]


@pytest.mark.parametrize("failure", ["empty_config", "source_error"])
def test_failed_run_preserves_last_good_output(tmp_path, monkeypatch, failure):
    site = tmp_path / "site"
    (site / "data").mkdir(parents=True)
    (site / "index.html").write_text("<html>last good</html>")
    (site / "data" / "latest.json").write_text('{"last": "good"}\n')
    before = {p: p.read_bytes() for p in site.rglob("*") if p.is_file()}

    cf = tmp_path / "c.yaml"
    if failure == "empty_config":
        cf.write_text("system: {}\n")
    else:
        cf.write_text(
            "sources: {huggingface: {enabled: true}}\nuse_cases:\n  uc:\n    benchmarks:\n      a:\n"
            "        enabled: true\n        source: huggingface\n        dataset_id: x/y\n"
            "        metric: accuracy\n        weight: 1\n"
            "        score: {scale: fraction, direction: higher_is_better}\n")

        def boom(*a, **k):
            raise SourceError("HTTP 500")

        monkeypatch.setattr(app, "collect", boom)
    assert app.main(["--config", str(cf), "--out", str(site)]) == 1
    assert {p: p.read_bytes() for p in site.rglob("*") if p.is_file()} == before


def test_huggingface_records_dataset_sha_and_uses_cache(tmp_path):
    b = cfg().benchmarks["a"]
    calls = []

    def get(url, headers=None):
        calls.append(url)
        return fixture("hf_dataset_info.json") if url.endswith("/x/y") else fixture("hf_leaderboard.json")

    cache = Cache(tmp_path / "cache")
    rev, rows = huggingface.fetch(b, {}, "t", None, get=get, cache=cache)
    assert rev == "0123456789abcdef0123456789abcdef01234567" and rows[0].source_revision == rev
    assert cache.hits == []
    cache2 = Cache(tmp_path / "cache")
    huggingface.fetch(b, {}, "t", None, get=get, cache=cache2)
    # The revision lookup is always live; only the leaderboard body comes from cache.
    assert len(cache2.hits) == 1 and rev in cache2.hits[0]
    assert sum(u.endswith("/leaderboard") for u in calls) == 1

    def bad(url, headers=None):
        return {"sha": "main"}

    with pytest.raises(SourceError):
        huggingface.fetch(b, {}, "t", None, get=bad)


def test_cache_key_includes_revision_and_corrupt_entries_refetch(tmp_path):
    cache = Cache(tmp_path)
    assert cache.get_or_fetch(("s", "rev1", "f"), lambda: 1) == 1
    assert cache.get_or_fetch(("s", "rev2", "f"), lambda: 2) == 2   # new revision, no stale hit
    assert cache.hits == []
    assert cache.get_or_fetch(("s", "rev1", "f"), lambda: 3) == 1
    assert cache.hits == ["s|rev1|f"]
    for f in tmp_path.glob("*.json"):
        f.write_text("{not json")
    assert cache.get_or_fetch(("s", "rev1", "f"), lambda: 4) == 4


def test_codesota_fixture_registry_with_cache(tmp_path):
    reg = fixture("codesota_registry.json")
    c = cfg({"a": BENCH(weight=1, source="codesota", dataset_id="swe-bench-verified-agentic",
                        metric="resolve-rate", require_verified=True)})
    rows = codesota.parse_registry(reg, [c.benchmarks["a"]], "s" * 40, "t",
                                   {"registry_repo": "o/r", "registry_path": "registry"})
    assert {r.model_id: r.verification_status for r in rows} == {
        "Claude Opus 4.5": "verified", "GPT-5": "unverified"}
    assert rows[1].result_url.startswith("https://github.com/o/r/blob/")

    sha = "a" * 40
    urls = []

    def get(url, **kw):
        urls.append(url)
        if "api.github.com" in url:
            assert kw.get("headers") == {"Authorization": "Bearer " + "test-token"}
            return {"sha": sha}
        return reg[url.rsplit("/", 1)[1][:-5]]

    cfg_cs = {"registry_repo": "o/r", "registry_path": "registry", "registry_ref": "master"}
    cache = Cache(tmp_path)
    codesota.fetch_registry(cfg_cs, get, cache, token="test-token")
    n = len(urls)
    codesota.fetch_registry(cfg_cs, get, Cache(tmp_path), token="test-token")
    assert len(urls) == n + 1 and all("raw.githubusercontent" not in u for u in urls[n:])  # only the SHA lookup


EXPORT_CFG = {"allowed_hosts": ["data.example.com"]}


def export_bench(fmt, **over):
    return parse_config({
        "sources": {"export": {"enabled": True, **EXPORT_CFG}},
        "use_cases": {"uc": {"benchmarks": {"a": BENCH(
            source="export", weight=1, export_url=f"https://data.example.com/r.{fmt}",
            export_format=fmt, artifact_version="v1.2.0", **over)}}},
    }).benchmarks["a"]


@pytest.mark.parametrize("fmt", ["csv", "json"])
def test_export_adapter_parses_documented_formats(fmt):
    b = export_bench(fmt)
    rev, rows = export.fetch(b, EXPORT_CFG, "t", get=lambda url, accept: (FIX / f"export.{fmt}").read_text())
    assert rev == "v1.2.0"
    assert [(r.model_id, r.raw_value, r.verification_status) for r in rows] == [
        ("model-a", 81.5, "verified"), ("model-b", 64.0, "unverified")]
    assert rows[1].result_url == "https://data.example.com/r." + fmt


def test_export_adapter_rejects_bad_input_and_hosts():
    b = export_bench("csv")
    for text in ("model_id\nm\n", "model_id,value\nm,nan\n", "model_id,value\nm,abc\n",
                 "model_id,value\nm,1\nm,2\n", "model_id,value\n"):
        with pytest.raises(SourceError):
            export.parse_export(text, b, "t")
    with pytest.raises(SourceError):
        export.fetch(b, {"allowed_hosts": ["other.example.com"]}, "t", get=lambda *a, **k: "")
    with pytest.raises(ConfigError):   # host not allowlisted
        parse_config({"sources": {"export": {"enabled": True, "allowed_hosts": ["x.com"]}},
                      "use_cases": {"uc": {"benchmarks": {"a": BENCH(
                          source="export", export_url="https://evil.com/r.csv",
                          export_format="csv", artifact_version="v1")}}}})
    for bad in ({"export_url": "http://data.example.com/r.csv"}, {"export_format": "html"},
                {"artifact_version": ""}):
        with pytest.raises(ConfigError):
            parse_config({"sources": {"export": {"enabled": True, **EXPORT_CFG}},
                          "use_cases": {"uc": {"benchmarks": {"a": BENCH(**{
                              "source": "export", "export_url": "https://data.example.com/r.csv",
                              "export_format": "csv", "artifact_version": "v1", **bad})}}}})


SHA = "a" * 40


def github_bench(**over):
    return parse_config({
        "sources": {"github": {"enabled": True}},
        "use_cases": {"uc": {"benchmarks": {"a": BENCH(**{
            "source": "github", "weight": 1, "repo": "o/r", "path": "data/board.csv",
            "export_format": "csv", "model_field": "model", "value_field": "avg_score",
            "score": {"scale": "bounded", "direction": "higher_is_better", "min": 0, "max": 2}, **over})}}},
    }).benchmarks["a"]


def test_github_file_pins_commit_and_maps_columns(tmp_path):
    b = github_bench()
    calls = []

    def get_json(url, headers=None):
        calls.append(url)
        return {"sha": SHA}

    def get_text(url, accept):
        calls.append(url)
        return "rank,model,avg_score\n1,org/m@reasoning=high,1.9\n2,org/m@reasoning=none,0.5\n"

    rev, rows = github_file.fetch(b, "t", get_json=get_json, get_text=get_text, cache=Cache(tmp_path))
    assert rev == SHA and calls[1] == f"https://raw.githubusercontent.com/o/r/{SHA}/data/board.csv"
    assert [(r.model_id, r.raw_value) for r in rows] == [("org/m@reasoning=high", 1.9), ("org/m@reasoning=none", 0.5)]
    assert rows[0].result_url == f"https://github.com/o/r/blob/{SHA}/data/board.csv"
    assert scoring.normalize(rows[0].raw_value, b) == pytest.approx(95)
    github_file.fetch(b, "t", get_json=get_json, get_text=lambda *a, **k: pytest.fail("refetched"), cache=Cache(tmp_path))
    for text in ("model,other\nm,1\n", "model,avg_score\nm,x\n", "model,avg_score\n"):
        with pytest.raises(SourceError):
            github_file.parse(text, b, SHA, "t")
    dup = github_file.parse("model,avg_score\nm,1\nm,2\n", b, SHA, "t")
    assert len({r.source_record_id for r in dup}) == 2   # kept apart; scoring resolves the conflict


def test_github_file_config_rejects_unsafe_paths_and_repos():
    for bad in ({"path": "../secrets.csv"}, {"path": "/abs.csv"}, {"path": "board.html"},
                {"repo": "not-a-repo"}, {"export_format": "html"}, {"value_field": "a b"}):
        with pytest.raises(ConfigError):
            github_bench(**bad)


def test_hf_results_uses_latest_file_per_model_at_pinned_sha():
    b = parse_config({
        "sources": {"hf_results": {"enabled": True}},
        "use_cases": {"uc": {"benchmarks": {"a": BENCH(
            source="hf_results", weight=1, dataset_id="v/results", metric="fcr",
            value_field="results.fcr.fcr", score={"scale": "percent", "direction": "higher_is_better"})}}},
    }).benchmarks["a"]
    files = {
        "org/m1/results_2026-01-01 00:00:00.json": 90.0,
        "org/m1/results_2026-02-01 00:00:00.json": 95.5,
        "org/m 2/results_2026-03-01 00:00:00.json": 80.0,
    }
    siblings = [{"rfilename": f} for f in [*files, "README.md", "org/m1/notes.json"]]

    def get(url, headers=None):
        if url.endswith("/api/datasets/v/results"):
            return {"sha": SHA, "siblings": siblings}
        assert f"/resolve/{SHA}/" in url and " " not in url
        path = urllib.parse.unquote(url.split(f"/resolve/{SHA}/")[1])
        return {"results": {"fcr": {"fcr": files[path]}}}

    rev, rows = hf_results.fetch(b, {}, "t", get=get)
    assert rev == SHA
    assert [(r.model_id, r.raw_value, r.evaluation_date) for r in rows] == [
        ("org/m 2", 80.0, "2026-03-01"), ("org/m1", 95.5, "2026-02-01")]
    with pytest.raises(SourceError):
        hf_results.fetch(b, {}, "t", get=lambda url, headers=None: {"sha": SHA, "siblings": siblings}
                         if "/api/" in url else {"results": {}})


@pytest.mark.parametrize("raw_id,key", [
    ("anthropic/claude-opus-4-5-20251101", "claude-opus-4.5"),
    ("Claude Opus 4.5", "claude-opus-4.5"),
    ("anthropic/claude-3.7-sonnet:thinking@reasoning=default", "claude-3.7-sonnet"),
    ("openai/gpt-5-high-2025-08-07", "gpt-5"),
    ("GPT-6.3 Astra (Max)", "gpt-6.3-astra"),
    ("zai-org/glm-4p7", "glm-4.7"),
    ("google/gemma-3-27b", "gemma-3-27b"),
    ("gpt-6-astra-pro", "gpt-6-astra-pro"),
])
def test_model_key_normalizes_naming_conventions(raw_id, key):
    assert model_key(raw_id) == key


def test_normalized_matching_joins_sources_and_keeps_best_variant():
    c = cfg(model_matching="normalized")
    out = scoring.score_run(c, [
        raw("org/model-x@reasoning=low", "a", 0.4), raw("org/model-x@reasoning=high", "a", 0.9),
        raw("Model X", "b", 0.5), raw("Model One", "b", 0.1),
    ])["uc"]
    top = out[0]
    assert top["model"] == "model-x" and top["score"] == pytest.approx(70) and top["eligible"]
    a = next(o for o in top["observations"] if o["benchmark"] == "a")
    assert a["model_id_as_reported"] == "org/model-x@reasoning=high" and a["variants_considered"] == 2
    assert out[1]["model"] == "model-1"   # reviewed alias still applies
    with pytest.raises(scoring.ScoringError):   # exact mode keeps failing on conflicts
        scoring.score_run(cfg(), [raw("m", "a", 0.1), raw("m", "a", 0.2)])


def sub_cfg(**over):
    return parse_config({
        "system": {"minimum_weighted_coverage": 0.8, "model_matching": "normalized"},
        "sources": {"huggingface": {"enabled": True}},
        "use_cases": {"uc": {"name": "UC", "subcategories": {"s1": {"name": "One"}, "s2": "Two"}, "benchmarks": {
            "a": BENCH(weight=0.25, subcategory="s1"), "b": BENCH(weight=0.25, subcategory="s1"),
            "c": BENCH(weight=0.5, subcategory="s2"), **over}}},
    })


def test_subcategory_boards_rescale_weights_and_validate():
    c = sub_cfg()
    scores = scoring.score_run(c, [raw("m", "a", 1.0), raw("m", "b", 0.5), raw("n", "c", 0.6)])
    assert [r["eligible"] for r in scores["uc"]] == [False, False]   # neither covers 0.8 overall
    subs = scoring.subcategory_scores(c, scores)["uc"]
    assert subs["s1"][0]["model"] == "m" and subs["s1"][0]["score"] == pytest.approx(75) and subs["s1"][0]["eligible"]
    assert subs["s2"][0]["model"] == "n" and subs["s2"][0]["score"] == pytest.approx(60)
    snap = render.build_snapshot(c, scores, {"run_id": "r", "generated_at": "2026-01-01T00:00:00Z",
                                             "config_hash": "h" * 64, "source_revisions": {}, "app_revision": "x"})
    assert snap["use_cases"]["uc"]["subcategories"]["s2"]["name"] == "Two"
    page = render.render_html(snap)
    assert 'id="sp-uc-s1"' in page and "No model is ranked on this board yet" in page
    for bad in ({"c": BENCH(weight=0.5, subcategory="nope")}, {"c": BENCH(weight=0.5)}):
        with pytest.raises(ConfigError):
            sub_cfg(**bad)


def test_relative_scale_uses_snapshot_bounds():
    b = github_bench(score={"scale": "relative", "direction": "higher_is_better"})
    assert scoring.normalize(1500, b, (1000, 2000)) == 50
    with pytest.raises(scoring.ScoringError):
        scoring.normalize(1500, b, (1500, 1500))
    with pytest.raises(ConfigError):
        cfg({"a": BENCH(weight=1, score={"scale": "relative", "direction": "higher_is_better"})})


def hf_file_bench(**over):
    return parse_config({
        "sources": {"hf_file": {"enabled": True}},
        "use_cases": {"uc": {"benchmarks": {"a": BENCH(**{
            "source": "hf_file", "weight": 1, "repo": "o/board", "path": "lb/overall.json",
            "export_format": "json", "rows_field": "data.rows", "model_field": "name", "value_field": "score",
            "row_filter": {"eligible": True}, "score": {"scale": "percent", "direction": "higher_is_better"},
            **over})}}},
    }).benchmarks["a"]


def test_hf_file_reads_pinned_json_rows_with_filter(tmp_path):
    b = hf_file_bench()
    doc = {"data": {"rows": [{"name": "M1", "score": 70, "eligible": True},
                             {"name": "M2", "score": 90, "eligible": False}]}}
    urls = []

    def get_json(url, headers=None):
        urls.append(url)
        return {"sha": SHA}

    def get_text(url, headers=None, accept=None):
        urls.append(url)
        return json.dumps(doc)

    rev, rows = hf_file.fetch(b, {}, "t", get_json=get_json, get_text=get_text, cache=Cache(tmp_path))
    assert rev == SHA and urls == ["https://huggingface.co/api/datasets/o/board/revision/main",
                                   f"https://huggingface.co/datasets/o/board/resolve/{SHA}/lb/overall.json"]
    assert [(r.model_id, r.raw_value) for r in rows] == [("M1", 70.0)]
    space = hf_file_bench(repo_type="space", export_format="csv", rows_field=None, row_filter=None)
    assert hf_file._file_url(space, "https://huggingface.co", SHA, "blob").startswith("https://huggingface.co/spaces/o/board/blob/")
    for bad in ({"repo_type": "model"}, {"export_format": "csv"}):   # rows_field is JSON-only
        with pytest.raises(ConfigError):
            hf_file_bench(**bad)


def test_hf_file_reads_parquet(tmp_path):
    pa = pytest.importorskip("pyarrow")
    import pyarrow.parquet as pq
    buf = io.BytesIO()
    pq.write_table(pa.table({"name": ["A", "B"], "score": [1.0, 2.0], "eligible": ["true", "false"]}), buf)
    b = hf_file_bench(path="lb/x.parquet", export_format="parquet", rows_field=None)
    rev, rows = hf_file.fetch(b, {}, "t", get_json=lambda url, headers=None: {"sha": SHA},
                              get_bytes=lambda url, headers=None, accept=None: buf.getvalue(), cache=Cache(tmp_path))
    assert [(r.model_id, r.raw_value) for r in rows] == [("A", 1.0)]
    with pytest.raises(SourceError):
        hf_file.load_parquet(b"not parquet", b)


def test_render_strips_source_prefix_and_lists_every_use_case(tmp_path):
    c = parse_config({
        "sources": {"huggingface": {"enabled": True}},
        "use_cases": {k: {"name": k.upper(), "description": f"about {k}", "benchmarks": {f"{k}_b": BENCH(weight=1)}}
                      for k in ("one", "two")},
    })
    scores = scoring.score_run(c, [raw("org/model-x", "one_b", 0.8), raw("org/model-y", "two_b", 0.4)])
    meta = {"run_id": "r", "generated_at": "2026-01-01T00:00:00Z", "config_hash": "h" * 64,
            "source_revisions": {}, "app_revision": "x"}
    page = render.render_html(render.build_snapshot(c, scores, meta))
    assert 'id="uc-one"' in page and 'id="uc-two"' in page and "about two" in page
    assert ">org/model-x<" in page and 'title="huggingface:org/model-x"' in page


def run_config(path, weight_split=False, penalty=0):
    path.write_text(
        f"system: {{missing_score_penalty: {penalty}}}\n"
        "sources: {huggingface: {enabled: true}}\nuse_cases:\n  uc:\n    name: UC\n    benchmarks:\n      a:\n"
        "        enabled: true\n        source: huggingface\n        dataset_id: x/y\n"
        "        metric: accuracy\n        weight: 1\n        name: <b>A</b>\n"
        "        score: {scale: fraction, direction: higher_is_better}\n")
    return path


def do_run(tmp_path, name, value, penalty=0, run_id=None):
    out = tmp_path / name
    cf = run_config(tmp_path / f"{name}.yaml", penalty=penalty)
    hist = tmp_path / "hist"
    snap = app.run(cf, out, raws_override=([raw("m", "a", value)], {"huggingface:x/y": "t"}),
                   history_dir=hist, summary_path=tmp_path / f"{name}.md")
    for f in (out / "data" / "history").glob("*.json"):   # what the workflow persists
        hist.mkdir(exist_ok=True)
        (hist / f.name).write_text(f.read_text())
    return snap, out


def test_history_records_version_break_only_when_definitions_change(tmp_path, monkeypatch):
    ids = iter(["20260101T000000Z", "20260115T000000Z", "20260201T000000Z"])

    class FakeNow:
        @staticmethod
        def now(tz):
            from datetime import datetime
            return datetime.strptime(next(ids), "%Y%m%dT%H%M%SZ").replace(tzinfo=tz)

    monkeypatch.setattr(app, "datetime", FakeNow)
    first, _ = do_run(tmp_path, "r1", 0.5)
    assert first["history"]["runs"][0]["changes"] == ["initial release"] and first["history"]["epoch"] == 1
    second, _ = do_run(tmp_path, "r2", 0.6)                 # new scores only: still comparable
    assert second["history"]["epoch"] == 1 and not second["history"]["runs"][-1]["version_break"]
    third, out = do_run(tmp_path, "r3", 0.6, penalty=10)    # penalty changed: version break
    run = third["history"]["runs"][-1]
    assert run["version_break"] and third["history"]["epoch"] == 2
    assert any("missing_score_penalty" in c for c in run["changes"])
    assert [r["run_id"] for r in third["history"]["runs"]] == sorted(r["run_id"] for r in third["history"]["runs"])
    assert len(list((out / "data" / "history").glob("*.json"))) == 3     # prior records carried forward
    page = (out / "index.html").read_text()
    assert "version break" in page and "<b>A</b>" not in page and "&lt;b&gt;A&lt;/b&gt;" in page
    assert "Methodology" in page and "transform:" in page and "Change log" in page


def test_history_fails_closed_on_corrupt_or_duplicate_records(tmp_path):
    (tmp_path / "20260101T000000Z.json").write_text("{not json")
    with pytest.raises(history.HistoryError):
        history.load(tmp_path)
    (tmp_path / "20260101T000000Z.json").write_text('{"run_id": "other", "epoch": 1}')
    with pytest.raises(history.HistoryError):
        history.load(tmp_path)
    c = cfg()
    rec = history.build_record(c, {}, {"run_id": "r1", "generated_at": "t"}, [])
    with pytest.raises(history.HistoryError):
        history.build_record(c, {}, {"run_id": "r1", "generated_at": "t"}, [rec])


def test_alpha_stage_suppresses_epochs_until_stable():
    meta = lambda rid: {"run_id": rid, "generated_at": "t"}  # noqa: E731
    first = history.build_record(cfg(release_stage="alpha"), {}, meta("r1"), [])
    changed = history.build_record(cfg(release_stage="alpha", missing_score_penalty=10), {}, meta("r2"), [first])
    assert (changed["epoch"], changed["version_break"], changed["changes"]) == (1, False, [])
    stable = history.build_record(cfg(missing_score_penalty=10), {}, meta("r3"), [first, changed])
    assert stable["epoch"] == 2 and stable["version_break"]
    assert "release_stage changed: 'alpha' -> 'stable'" in stable["changes"]
    with pytest.raises(ConfigError):
        cfg(release_stage="beta")


def test_alias_and_benchmark_changes_are_version_breaks():
    a, b = cfg({"a": BENCH(weight=1)}), cfg({"a": BENCH(weight=1), "b": BENCH(weight=0.5, enabled=False)})
    assert history.diff(history.definitions(a), history.definitions(b)) == []   # disabled adds nothing
    c = cfg({"a": BENCH(weight=0.5), "b": BENCH(weight=0.5)})
    reasons = history.diff(history.definitions(a), history.definitions(c))
    assert "benchmark added: b" in reasons and any("weight changed" in r for r in reasons)
    d = parse_config({**a.raw, "model_aliases": {"model-1": ["Model One", "M1"]}})
    assert any("aliases changed" in r for r in history.diff(history.definitions(a), history.definitions(d)))


def test_summary_lists_changed_scores_and_degraded_sources(tmp_path):
    snap, _ = do_run(tmp_path, "s1", 0.5)
    prior = {"scores": {"uc": {"huggingface:m": {"score": 40.0, "eligible": True}, "gone|x": {"score": 10.0, "eligible": True}}}}
    snap["meta"]["source_status"] = {"huggingface": {"status": "no_data", "records": 0}}
    snap["meta"]["cache_hits"] = ["k"]
    text = summary.build_summary(snap, prior)
    assert "40.00 → 50.00" in text and "removed" in text and "gone\\|x" in text
    assert "huggingface: no\\_data" in text and "served from cache" in text
    assert "no score changes" in summary.build_summary(snap, {"scores": {"uc": {"huggingface:m": {"score": 50.0}}}}).lower()
    fail = summary.failure_summary(SourceError("boom | <img>\nHTTP 500"))
    assert "failed" in fail and "<img>" not in fail and "\n\n**Error:** boom" in fail


def test_failed_run_writes_failure_summary(tmp_path):
    cf = tmp_path / "empty.yaml"
    cf.write_text("system: {}\n")
    md = tmp_path / "summary.md"
    assert app.main(["--config", str(cf), "--out", str(tmp_path / "site"), "--summary", str(md)]) == 1
    assert "refresh failed" in md.read_text().lower()


def test_workflow_actions_and_requirements_are_pinned():
    root = Path(__file__).parent.parent
    for wf in (root / ".github" / "workflows").glob("*.yml"):
        uses = re.findall(r"uses:\s*(\S+)(.*)", wf.read_text())
        assert uses
        for ref, rest in uses:
            assert re.fullmatch(r"[\w.-]+/[\w./-]+@[0-9a-f]{40}", ref), ref
            assert re.search(r"#\s*v\d", rest), f"{ref} needs a version comment"
    for line in (root / "requirements.txt").read_text().split():
        assert re.fullmatch(r"[\w.-]+==[\w.]+", line), line


def test_pages_workflow_publishes_default_branch_pushes_without_history_loop():
    root = Path(__file__).parent.parent
    workflow = yaml.load((root / ".github" / "workflows" / "refresh.yml").read_text(),
                         Loader=yaml.BaseLoader)
    assert workflow["on"]["push"]["paths-ignore"] == ["docs/data/history/**"]
    assert workflow["on"]["push"]["branches"] == ["main"]
    assert workflow["on"]["pull_request"]["paths-ignore"] == ["docs/data/history/**"]
    assert "schedule" in workflow["on"] and "workflow_dispatch" in workflow["on"]
    default_branch = "github.ref == format('refs/heads/{0}', github.event.repository.default_branch)"
    test_job = workflow["jobs"]["test"]
    test_runs = "\n".join(step.get("run", "") for step in test_job["steps"])
    assert "if" not in test_job and "pytest" in test_runs and "src.main" not in test_runs   # offline only
    assert workflow["jobs"]["build"]["needs"] == "test"
    assert "if" not in workflow["jobs"]["build"]          # pull requests build too
    assert workflow["jobs"]["deploy"]["if"] == default_branch
    assert workflow["jobs"]["persist-history"]["if"] == default_branch
    build_steps = workflow["jobs"]["build"]["steps"]
    assert not any(step.get("uses", "").startswith("actions/configure-pages@") for step in build_steps)
    assert any("src.main" in step.get("run", "") for step in build_steps)
    artifact = next(step for step in build_steps if step.get("uses", "").startswith("actions/upload-pages-artifact@"))
    assert artifact["with"]["path"] == "build/site"
    uploads = [step for step in build_steps if step.get("uses", "").startswith(("actions/upload-pages-artifact@",
                                                                                  "actions/upload-artifact@"))]
    assert uploads and all(step["if"] == "github.event_name != 'pull_request'" for step in uploads)
    deploy_actions = [step["uses"].split("@")[0] for step in workflow["jobs"]["deploy"]["steps"] if "uses" in step]
    assert deploy_actions.index("actions/configure-pages") < deploy_actions.index("actions/deploy-pages")
    persist_runs = "\n".join(step.get("run", "") for step in workflow["jobs"]["persist-history"]["steps"])
    assert "rm -f docs/data/history/*.json" in persist_runs and "git add -A docs/data/history" in persist_runs


def test_config_validates_retention_and_watchlist_settings():
    for bad in ({"retention_days": 0}, {"retention_days": -5}, {"retention_days": True},
                {"min_watchlist_benchmarks": 0}, {"min_watchlist_benchmarks": False}):
        with pytest.raises(ConfigError):
            cfg(**bad)


def test_rolling_alias_exclusion_and_observation_cutoff():
    from datetime import datetime, timezone
    from src.models import is_rolling_alias

    assert is_rolling_alias("chatgpt-image-latest")
    assert is_rolling_alias("openai/gpt-4o-latest")
    assert not is_rolling_alias("claude-opus-5.5")
    assert not is_rolling_alias("gpt-6.3-astra")

    c = cfg({"a": BENCH(weight=1)}, model_matching="normalized", retention_days=730)
    now = datetime(2026, 12, 25, tzinfo=timezone.utc)
    rows = scoring.score_run(c, [
        raw("claude-opus-5.5", "a", 0.9, evaluation_date="2026-06-01"),
        raw("old-model-1.0", "a", 0.95, evaluation_date="2024-01-01"),
        raw("chatgpt-image-latest", "a", 0.99, evaluation_date="2026-12-01"),
    ], now=now)["uc"]
    assert [r["model"] for r in rows] == ["claude-opus-5.5"]


def test_long_tail_pruning_preserves_single_benchmark_subcategories():
    c = parse_config({
        "system": {
            "minimum_weighted_coverage": 0.8,
            "model_matching": "normalized",
            "min_watchlist_benchmarks": 2,
        },
        "sources": {"huggingface": {"enabled": True}},
        "use_cases": {"uc": {
            "name": "UC",
            "subcategories": {"s1": {"name": "One"}, "s2": {"name": "Two"}},
            "benchmarks": {
                "a": BENCH(weight=0.25, subcategory="s1"),
                "b": BENCH(weight=0.25, subcategory="s1"),
                "c": BENCH(weight=0.5, subcategory="s2"),
            },
        }},
    })
    scores, subs = scoring.score_all(c, [
        raw("broad-model", "a", 0.8), raw("broad-model", "b", 0.9), raw("broad-model", "c", 0.7),
        raw("watch-model", "a", 0.9), raw("watch-model", "b", 0.8),
        raw("single-sub-model", "c", 0.95),
    ])
    # Combined board keeps eligible + >=2-benchmark watchlist, pruning single-benchmark model.
    assert [(r["model"], r["eligible"]) for r in scores["uc"]] == [
        ("broad-model", True), ("watch-model", False),
    ]
    # Subcategory s2 (1 benchmark) still ranks single-sub-model because it has 100% coverage there.
    assert [r["model"] for r in subs["uc"]["s2"]] == ["single-sub-model", "broad-model"]
    assert all(r["eligible"] for r in subs["uc"]["s2"])
    # Compact history snapshot stores only eligible models.
    rec = history.build_record(c, scores, {"run_id": "20261225T000000Z", "generated_at": "2026-12-25T00:00:00Z"}, [])
    assert list(rec["scores"]["uc"]) == ["broad-model"]


def test_history_pruning_deletes_expired_records_on_write(tmp_path, monkeypatch):
    from datetime import datetime, timezone

    hist = tmp_path / "hist"
    hist.mkdir()
    c = load_config(run_config(tmp_path / "c.yaml"))
    old_rec = history.build_record(
        c, {"uc": [{"model": "m", "score": 50.0, "eligible": True}]},
        {"run_id": "20240101T000000Z", "generated_at": "2024-01-01T00:00:00Z"}, [],
    )
    recent_rec = history.build_record(
        c, {"uc": [{"model": "m", "score": 60.0, "eligible": True}]},
        {"run_id": "20260601T000000Z", "generated_at": "2026-06-01T00:00:00Z"}, [old_rec],
    )
    for rec in (old_rec, recent_rec):
        (hist / f"{rec['run_id']}.json").write_text(json.dumps(rec))

    out = tmp_path / "site"
    (out / "data" / "history").mkdir(parents=True)
    (out / "data" / "history" / "20240101T000000Z.json").write_text(json.dumps(old_rec))

    class FixedNow:
        @staticmethod
        def now(tz):
            return datetime(2026, 12, 25, 0, 0, 0, tzinfo=timezone.utc)

    monkeypatch.setattr(app, "datetime", FixedNow)
    snap = app.run(tmp_path / "c.yaml", out, raws_override=([raw("m", "a", 0.7)], {"huggingface:x/y": "t"}),
                   history_dir=hist)
    written = sorted(p.name for p in (out / "data" / "history").glob("*.json"))
    assert written == ["20260601T000000Z.json", "20261225T000000Z.json"]
    assert [r["run_id"] for r in snap["history"]["runs"]] == ["20260601T000000Z", "20261225T000000Z"]


def test_hf_results_skips_fetching_files_older_than_cutoff():
    from datetime import datetime, timezone

    b = parse_config({
        "sources": {"hf_results": {"enabled": True}},
        "use_cases": {"uc": {"benchmarks": {"a": BENCH(
            source="hf_results", weight=1, dataset_id="v/results", metric="fcr",
            value_field="results.fcr", score={"scale": "percent", "direction": "higher_is_better"})}}},
    }).benchmarks["a"]
    siblings = [
        {"rfilename": "org/old/results_2023-05-01 00:00:00.json"},
        {"rfilename": "org/new/results_2026-05-01 00:00:00.json"},
    ]
    fetched = []

    def get(url, headers=None):
        fetched.append(url)
        if url.endswith("/api/datasets/v/results"):
            return {"sha": SHA, "siblings": siblings}
        return {"results": {"fcr": 92.0}}

    _, rows = hf_results.fetch(
        b, {}, "2026-12-25T00:00:00Z", get=get,
        retention_days=730, now=datetime(2026, 12, 25, tzinfo=timezone.utc),
    )
    assert [(r.model_id, r.evaluation_date) for r in rows] == [("org/new", "2026-05-01")]
    assert not any("org/old" in u for u in fetched)


def test_github_and_hf_file_support_yaml_jsonl_and_date_field():
    yb = github_bench(path="data/board.yml", export_format="yaml", model_field="model",
                      value_field="pass_rate_2", date_field="date",
                      score={"scale": "percent", "direction": "higher_is_better"})
    yml_text = "- model: m-1\n  pass_rate_2: 72.5\n  date: 2026-04-10\n"
    rows = github_file.parse(yml_text, yb, SHA, "t")
    assert [(r.model_id, r.raw_value, r.evaluation_date) for r in rows] == [("m-1", 72.5, "2026-04-10")]

    jb = hf_file_bench(path="results.jsonl", export_format="jsonl", rows_field=None,
                       model_field="submission_name", value_field="aggregate_score",
                       date_field="submitted_at", row_filter={"status": "completed"},
                       score={"scale": "fraction", "direction": "higher_is_better"})
    jsonl_text = (
        '{"submission_name": "cad-m1", "aggregate_score": 0.42, "submitted_at": "2026-06-05T13:57:48Z", "status": "completed"}\n'
        '{"submission_name": "cad-bad", "aggregate_score": 0.99, "submitted_at": "2026-06-05T13:57:48Z", "status": "failed"}\n'
    )
    _, jrows = hf_file.fetch(
        jb, {}, "t",
        get_json=lambda url, headers=None: {"sha": SHA},
        get_text=lambda url, headers=None, accept=None: jsonl_text,
    )
    assert [(r.model_id, r.raw_value, r.evaluation_date) for r in jrows] == [("cad-m1", 0.42, "2026-06-05")]


def test_export_adapter_supports_zip_member_and_row_filter():
    import zipfile

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("runs.csv", "Model,Task,score,release_date,verified\n"
                                "model-x,Terminal-Bench,0.75,2026-08-01,true\n"
                                "model-y,Other,0.99,2026-08-01,true\n")
    b = export_bench(
        "zip", archive_member="runs.csv", model_field="Model", value_field="score",
        date_field="release_date", row_filter={"Task": "Terminal-Bench"},
    )
    rev, rows = export.fetch(b, EXPORT_CFG, "t", get_bytes=lambda url, accept: buf.getvalue())
    assert rev == "v1.2.0"
    assert [(r.model_id, r.raw_value, r.evaluation_date, r.verification_status) for r in rows] == [
        ("model-x", 0.75, "2026-08-01", "verified"),
    ]
    with pytest.raises(ConfigError):
        export_bench("zip", archive_member="../escape.csv")
    with pytest.raises(ConfigError):
        export_bench("csv", archive_member="runs.csv")
    with pytest.raises(SourceError):
        export.extract_zip_member(buf.getvalue(), "missing.csv", "a")
