# Anti-Maxing AI Leaderboard — Low-Level Design

**Status:** Core pipeline implemented (method version 2). There are three categories: `coding`, `visual` and `hallucination`. Each combines several benchmarks grouped into subcategories (see §1a). The enabled sources were verified against live data. SWE-bench Verified (`agentic_coding`) stays configured but disabled because its data is stale.
**Review date:** 2026-12-24

## 1a. Implementation update — categories and multi-source matching

- **Categories and subcategories.** Each use case declares `subcategories` and each benchmark names one. The site shows a combined board and, when a use case has at least two active subcategories, one board per subcategory. A subcategory board reuses the category's benchmark weights, rescaled to sum to 1 inside that subcategory. The same 0.8 coverage threshold applies. When a board has no eligible model, it shows a notice, and the tab opens on the first subcategory board that does have rankings.
- **`hf_file` adapter.** This reads a single JSON, CSV or Parquet file from a Hugging Face dataset or Space (`repo_type`). The `ref` is resolved to a commit SHA through `/api/{datasets|spaces}/{repo}/revision/{ref}`, and the file is fetched from `/resolve/{sha}/{path}`. Parquet is decoded with `pyarrow`. `rows_field` selects a nested row list, and `row_filter` keeps only rows whose (dotted) fields equal the given values. The `github` adapter shares this row parser. Duplicate model names inside one file are kept as separate rows and resolved by scoring.
- **Model matching.** With `system.model_matching: normalized`, raw IDs go through `src/models.py:model_key`, a deterministic normalizer. It drops the org prefix, dates, parentheticals, serving suffixes and trailing reasoning-effort tokens, and it canonicalizes version separators. Reviewed aliases are applied afterwards. No fuzzy matching is used. If several variants map to one key for the same benchmark, the best one is kept and its as-reported ID and variant count are recorded. `exact` mode keeps the original behaviour, where conflicting duplicates are an error.
- **`relative` scale (exception to §8).** Elo-style ratings such as LMArena have no fixed bounds. For these file sources only, the `relative` scale maps the snapshot's minimum–maximum to 0–100. The rule ID records this (`relative[lo,hi]/dir`). Scores are therefore cohort-relative and may shift when models are added; the methodology section discloses this.
- **Licensing.** Only sources with a clear licence are enabled: LMArena (CC BY 4.0), GameBench 2, Hi3DEval (MIT), Vectara, BullshitBench and CodeSOTA. BaxBench and ArtifactsBench were evaluated but left out because their result repositories have no licence. No public Blender-use benchmark with a licensed results file was found.

## 1. Summary and decisions

Build a static, reproducible leaderboard from source-published evaluation results. A scheduled GitHub Actions workflow fetches data from documented APIs/exports, validates and normalizes it, calculates domain scores, retains an auditable snapshot, renders a static site, and deploys that site to GitHub Pages.

The current repository contains only `config.yaml`. Its domain weights add to 1, but its source mappings are not yet safe to automate. In particular, it points at an undocumented `api.codesota.org` host, treats every Hub dataset as if it necessarily had a leaderboard, assumes metrics and score scales, and equates missing data with a model performing at zero. Resolve those issues before turning on scheduled publishing.

### Decisions

1. Use benchmark-specific, documented result feeds. Hugging Face is one supported adapter, not the default source for every benchmark just because a dataset lives on the Hub.
2. Use CodeSOTA's public registry JSON export for compatible result-level data; its documented live `/api/tasks` endpoint is useful for discovery but is not documented as a complete result export.
3. Use a structured public JSON/CSV artifact from the benchmark maintainer when one exists. Do not scrape rendered pages. If no reliable machine-readable score feed exists, keep that benchmark disabled until one is available or design an explicitly reviewed manual import.
4. Keep benchmark IDs, task IDs, metric, evaluation version, score direction, and scale explicit in configuration. Do not infer them from names or current leaderboard values.
5. Treat an incomplete or failed source fetch as a failed refresh, not as missing model scores. Publish only a fully validated run.
6. Apply weights against a fixed denominator. Do not renormalize weights for each model's available results. Show weighted coverage alongside score and make minimum eligibility explicit.
7. Describe the output as a **benchmark aggregate**, not proof that a model does not benchmark-max. Public benchmark scores alone cannot establish that claim.

## 2. Scope

### In scope

- Public benchmark result ingestion and provenance.
- Configurable, weighted development and reasoning categories.
- Consistent score normalization and missing-score treatment.
- Static leaderboard pages and machine-readable result data.
- Scheduled and manually triggered refreshes with GitHub Actions and GitHub Pages.
- Validation and audit history so score changes can be explained.

### Out of scope for the first release

- Running model evaluations or making paid model/API calls.
- Scraping benchmark websites or bypassing authentication/rate limits.
- Claiming independent verification where a source only reports a submission.
- Automatically deciding that two model names, benchmark versions, or metrics are equivalent.
- Detecting benchmark contamination or guaranteeing resistance to benchmark gaming.

## 3. Source review and current configuration blockers

### Hugging Face Hub

The Hub documents official benchmark dataset discovery and a dataset leaderboard endpoint:

- Discover official benchmarks: `GET https://huggingface.co/api/datasets?filter=benchmark:official`
- Fetch a registered leaderboard: `GET https://huggingface.co/api/datasets/{dataset_id}/leaderboard`
- Python client: [`HfApi.get_dataset_leaderboard`](https://huggingface.co/docs/huggingface_hub/package_reference/hf_api#huggingface_hub.HfApi.get_dataset_leaderboard)
- Data access guide: [Accessing Benchmark Leaderboard Data](https://huggingface.co/docs/hub/leaderboard-data-guide)
- Result format and verification caveats: [Evaluation Results](https://huggingface.co/docs/hub/eval-results)

The API returns entries with a model ID and score value, plus metadata such as verification status, source, filename, and notes. A dataset can have multiple tasks; task identity and task-specific score semantics must be checked against its `eval.yaml` and the live response. The Hub documentation also says this feature is a work in progress. Evaluation results may be community submitted, and visible does not necessarily mean independently verified or protocol-comparable. In particular, a benchmark's dataset repository and its leaderboard/results feed are separate things: confirm both before selecting this adapter.

`SWE-bench/SWE-bench_Verified` is a real dataset ID and is linked by the [SWE-bench project](https://github.com/SWE-bench/SWE-bench), but it is evaluation input, not automatically a model score feed. The official project site publishes a structured [`leaderboards.json`](https://github.com/SWE-bench/swe-bench.github.io/blob/master/data/leaderboards.json); validate its live schema and cohort metadata before using it. Do not assume its resolved rate is equivalent to the configured `pass@1` or comparable across agent scaffolds. The configured `berkeley-function-calling-leaderboard/bfcl_v2`, `OpenCompass/bullshit_bench`, `lighteval/MATH`, and bare `hotpotqa` IDs have not been established here as usable Hub benchmark leaderboards. A dataset existing on the Hub is not sufficient: its benchmark tag, task ID, result coverage, metric, and scale also need validation.

### CodeSOTA

The CodeSOTA registry documents its public data and licensing:

- Registry documentation and schema overview: [CodeSOTA registry README](https://github.com/kwikiel/codesota.com/blob/main/registry/README.md)
- Live task endpoint: [`https://www.codesota.com/api/tasks`](https://www.codesota.com/api/tasks)
- Public export: [`registry/`](https://github.com/kwikiel/codesota.com/tree/main/registry)
- The registry includes `manifest.json`, `datasets.json`, `models.json`, and `benchmark_results.json`; result records are associated to datasets, models, and sources by stable IDs.
- Registry reuse requires CC BY 4.0 attribution to [CodeSOTA](https://www.codesota.com), and a result's own source should also be cited.

The existing `https://api.codesota.org` base URL is not the documented host. The `/api/tasks` endpoint is described as areas, tasks, aggregates, and top results, so do not treat it as a complete model-by-benchmark result feed. Use the registry export for reproducible result ingestion; resolve and record one registry commit SHA at the start of each run, and fetch every JSON file from that same SHA.

The registry catalog helps identify, but does not by itself prove usable result coverage for, the configured CodeSOTA benchmarks. The reviewed catalog includes RULER (`396`), BFCL (`77`), and ARC-Challenge (`arc-challenge`); it contains HotpotQA (`hotpotqa`) and multiple MATH entries as well. The catalog includes dataset metadata, but whether a matching result record exists and is comparable must be checked in `benchmark_results.json`. `spider_v2` and Bullshit Bench were not found by name in the reviewed catalog. Registry entries can have different evidence/trust tiers, and the registry README notes that vendor self-reported results are retained; do not label every row "verified".

### Hallucination sources

- **Vectara Hallucination Leaderboard (HHEM).** The [repository](https://github.com/vectara/hallucination-leaderboard) (Apache-2.0) publishes only a README table. Per-model results are in the Hugging Face dataset [`vectara/results`](https://huggingface.co/datasets/vectara/results) as `<org>/<model>/results_<timestamp>.json`. The `hf_results` adapter:
  - resolves the dataset SHA once per run;
  - picks the newest results file for each model directory;
  - reads `results.factual_consistency_rate.factual_consistency_rate` (percent).

  Answer rate is not factored in.
- **BullshitBench.** [petergpt/bullshit-benchmark](https://github.com/petergpt/bullshit-benchmark) (MIT) publishes `data/latest/leaderboard.csv`. The `github` adapter resolves `ref` to a commit SHA and reads the file from `raw.githubusercontent.com` at that SHA. It maps `model` and `avg_score` (0–2, higher means more pushback on nonsensical premises).
- Rejected: `lechmazur/confabulations`, which is stale and has no license. CodeSOTA's hallucination coverage (a few SimpleQA rows) was too sparse to use.

Both adapters mark rows `verified` because the maintainer runs every evaluation; there are no community submissions.

### Existing benchmark mapping disposition

| Existing config entry | Review finding | Required action before enabling |
|---|---|---|
| Hugging Face `SWE-bench/SWE-bench_Verified`, `pass@1` | Dataset is evaluation input, not necessarily a score feed. SWE-bench publishes a structured leaderboard JSON. | Prefer the official leaderboard export if its schema is stable; record resolved rate, scaffold, run settings, and comparable cohort. Otherwise validate the exact Hub task and scorer. |
| CodeSOTA `spider_v2`, `exact_match` | Configured ID was not found in the reviewed public registry catalog. Spider 2.0 has Lite, Snow, and DBT variants; task setup is not generic SQL exact match. | Use the [official Spider 2 project](https://github.com/xlang-ai/Spider2) only if a documented, structured score source is available. Pin variant and evaluation revision; otherwise disable. |
| Hugging Face `berkeley-function-calling-leaderboard/bfcl_v2`, `accuracy` | Hub leaderboard existence, task, and metric were not established. BFCL has versioned categories and some executable tasks require API credentials. | Check the [Berkeley leaderboard](https://gorilla.cs.berkeley.edu/leaderboard.html#leaderboard) and [official evaluation harness](https://github.com/gorilla-llm/gorilla/tree/main/berkeley-function-call-leaderboard). Pin version/category and use a structured feed; otherwise disable. |
| CodeSOTA `ruler`, `accuracy` | Registry catalog contains RULER as `396`; that is not proof of compatible result rows. Scores depend on task mixture and context length. | Check [NVIDIA RULER](https://github.com/NVIDIA/RULER); pin benchmark version, task(s), context length(s), and aggregation rule. Do not flatten unlike context lengths into one unspecified score. |
| Hugging Face `OpenCompass/bullshit_bench`, `accuracy` | An applicable official Hub leaderboard and the stated metric were not established. | **Resolved:** replaced by [BullshitBench](https://github.com/petergpt/bullshit-benchmark) (`bullshit_bench`, `pushback` use case). The `github` adapter reads `data/latest/leaderboard.csv` at a resolved commit SHA and keeps the judge-panel `avg_score` (0–2) metric, not generic accuracy. |
| Hugging Face `lighteval/MATH`, `accuracy` | A dataset ID alone does not establish a Hub benchmark leaderboard. The Open LLM Leaderboard's MATH result is specifically level-5, four-shot exact match; other MATH variants are different. | Pin the intended MATH variant, split, shots, and grader. If using the Open LLM Leaderboard data, validate current refresh availability and preserve its exact protocol; do not call it generic accuracy. |
| CodeSOTA `arc_challenge`, `accuracy` | Catalog key is `arc-challenge`, not `arc_challenge`; catalog presence alone does not establish result coverage. Published ARC-Challenge protocols distinguish `acc` and `acc_norm`. | Map to the stable source ID and validate actual result records and whether the score is normalized accuracy. If using archived Open LLM Leaderboard data, label the 25-shot `acc_norm` protocol and the archive status. |
| Hugging Face `hotpotqa`, `f1` | The ID is underspecified and a benchmark leaderboard has not been established. CodeSOTA has a `hotpotqa` catalog entry with F1 metadata. | Prefer registry rows only if compatible results and sources exist. Pin distractor/fullwiki, split, answer F1 vs. joint/supporting-fact F1, and retrieval setup. |

This table is a review of the current proposal, not a declaration that these benchmarks are invalid. Keep a benchmark disabled until its mapping has evidence and can pass ingestion validation. Recheck the upstream source on each refresh and when changing a benchmark; do not silently substitute a similarly named dataset.

## 4. Proposed architecture

Keep the first implementation as a small Python batch program with four boundaries:

1. **Configuration and validation** — load `config.yaml`; reject invalid weights, unknown source names, missing task/metric/scale metadata, duplicate benchmark keys, and unapproved source URLs.
2. **Source adapters** — adapters for Hugging Face, the CodeSOTA registry, Hugging Face per-model results datasets (`hf_results`), commit-pinned GitHub repository files (`github`), and explicitly allowlisted structured benchmark JSON/CSV exports. Adapters return the same raw observation shape and retain source-specific metadata. Each benchmark may use only its configured adapter.
3. **Scoring** — canonicalize model IDs, normalize only using explicit benchmark metadata, compute category scores/coverage, and sort deterministically.
4. **Publishing** — render a static site and JSON snapshot from the same validated run; never recompute scores in the browser.

Suggested repository layout once implementation begins:

```text
config.yaml
requirements.txt
src/
  main.py
  config.py
  sources/
    huggingface.py
    codesota.py
  scoring.py
  render.py
tests/
  fixtures/
docs/
  index.html
  data/latest.json
.github/workflows/refresh.yml
```

Avoid adding pandas solely to produce tables; standard Python plus a small HTML/template renderer is sufficient for the initial static site. If a dependency is introduced, pin or constrain it and run dependency vulnerability checks. Do not create a generic scraper adapter; unsupported HTML tables are a manual review/disable condition, not an invitation to scrape.

## 5. Configuration contract

Retain `system`, `sources`, `use_cases`, and aliases as concepts, but make each benchmark mapping self-describing. A production schema should include:

```yaml
system:
  update_frequency: twice-monthly
  missing_score_penalty: 0
  minimum_weighted_coverage: 0.8

sources:
  huggingface:
    enabled: true
    base_url: https://huggingface.co
  codesota:
    enabled: true
    registry_url: https://github.com/kwikiel/codesota.com/tree/main/registry

use_cases:
  reasoning:
    name: Reasoning & Analysis
    benchmarks:
      arc_challenge:
        source: codesota
        dataset_id: arc-challenge
        metric: accuracy
        weight: 0.33
        score:
          scale: fraction
          direction: higher_is_better
```

The example shows the shape only; it is not an approval of the mappings or weights. Before implementation, agree and validate the final benchmark catalog. Each enabled benchmark should declare:

- Stable internal key, display name, owning source, and immutable source dataset ID.
- Source task ID, split, and configuration when applicable.
- Metric and any source result aggregation rule.
- Raw value unit/range and direction (`higher_is_better` or `lower_is_better`).
- Evaluation protocol/version and a link to its primary documentation.
- Whether scores must be verified, and how other verification states are displayed.
- Domain weight and explicit replacement/deprecation metadata when benchmark versions change.

At validation time, weights for each use case must sum to 1 within a small floating-point tolerance. Do not silently normalize invalid weights. Disabled or unverified benchmarks must not contribute weight; update the remaining weights explicitly in a reviewed config change. Validate aliases for collisions and preserve provider/model variants instead of merging them based on fuzzy text matching.

## 6. Data contracts and provenance

Represent each fetched result as an immutable raw observation:

```text
RawScore {
  source, source_record_id, source_revision, fetched_at,
  model_id, benchmark_key, source_dataset_id, task_id,
  metric, raw_value, raw_unit, evaluation_date,
  verification_status, evaluation_protocol, result_url
}
```

Store normalized observations separately, retaining the raw value:

```text
NormalizedScore {
  raw_score_ref, canonical_model_id, normalized_score_0_to_100,
  normalization_rule_id
}
```

Every published run should include a run ID/time, configuration hash, source snapshot revisions, source fetch status, benchmark coverage, and application revision. Keep source record links and verification status visible in the JSON so a reader can trace a score back to its evidence.

Canonical model aliases are exact, reviewed mappings. Unknown IDs remain stable source-qualified IDs; they must not be dropped or merged using fuzzy matching. Display a canonical name together with enough provider/variant detail to distinguish base, instruct, hosted, and dated versions.

## 7. Ingestion and refresh behavior

For each configured source:

1. Resolve the current source revision once (for CodeSOTA, the registry commit SHA; for project exports, the repository commit/tag or explicit artifact version). Fetch source files from that revision, not a mixture of moving `main` URLs.
2. Fetch only configured benchmark/task data. For Hugging Face, use the public leaderboard API/client only when a registered leaderboard applies; for CodeSOTA, join result records to dataset/model/source registry records by ID; for benchmark project exports, parse only documented structured JSON/CSV with schema checks.
3. Record fetch time and source evaluation date separately. Do not present retrieval time as evaluation time.
4. Apply bounded retries with exponential backoff and jitter to transient errors and HTTP 429 responses; respect `Retry-After`, set connect/read timeouts, and do not retry permanent 4xx responses indefinitely.
5. Validate HTTP success, JSON shape, required identifiers, numeric/finite scores, recognized metric/unit, duplicate rows, and benchmark/task identity.
6. Require a successful and complete fetch for every enabled source/benchmark. A request failure, truncated export, changed schema, or zero results where results are expected fails the refresh and leaves the last published site untouched.

Cache only to reduce repeated API load, with cache keys including source revision and benchmark/task identity. A cache hit must not be presented as a fresh source observation. If a source changes schema, fail closed with a clear error and preserve the last-known-good deployment.

## 8. Normalization, missing data, and ranking

Never guess the unit from a value alone. For a known fraction, multiply by 100; for a known percentage, preserve the value. For a metric with explicit fixed bounds `min` and `max`, map linearly:

```text
higher-is-better: 100 * (value - min) / (max - min)
lower-is-better:  100 * (max - value) / (max - min)
```

Validate bounds and reject out-of-range values unless a benchmark-specific documented rule says otherwise. Do not min-max scale against the models present in a given refresh (the one documented exception is the `relative` scale for unbounded rating feeds; see §1a): that makes scores and trends change when the cohort changes. Do not average incompatible tasks/variants or mix units. A 0–100 aggregate is a comparison index, not a claim that different benchmarks measure the same construct.

For model `m` in category `c`, with configured weights `w_i`, observed normalized values `s_{m,i}`, and configured missing penalty `p`:

```text
category_score(m, c) = Σ_i w_i * (s_{m,i} if observed else p)
weighted_coverage(m, c) = Σ_i w_i for observed benchmarks
```

Weights remain fixed and sum to 1. Do not divide by observed weight; that would let a model with one excellent result outrank a broadly tested model based on only the available subset. The existing default penalty of zero is a deliberate strong penalty for *unreported* results; it is not evidence that an untested model scored zero. Show score, coverage, observed benchmark count, and missing benchmark list together. Only mark a row eligible for the primary ranking when it meets the configured coverage threshold; show lower-coverage rows separately or visibly flagged. Do not treat source fetch failure as model-level missing data.

Publish both category rankings and the underlying per-benchmark observations. Preserve tie behavior with deterministic secondary ordering (coverage, then canonical model ID) and document it. Add no hidden quality bonus or dynamic weight changes.

## 9. Site output

Generate a static `docs/` site containing:

- Landing page with latest successful refresh time and run/config/source revisions.
- One leaderboard table per use case, sorted by score.
- Per-model score, coverage, benchmark-level values, missing data, and verification state.
- Benchmark definitions, current weights, score transforms, penalty, eligibility threshold, and an explanation of what the aggregate does and does not mean.
- Source links and a methodology/change log for benchmark additions, removals, versions, and aliases.
- Machine-readable `docs/data/latest.json` with the exact values used to render the page.
- Optional date-stamped history snapshots for trend charts. Do not imply time-series comparability across a benchmark/protocol version change; mark a break in the chart and retain the prior data.

Render all remote model names and metadata as escaped text, not raw HTML. Only use controlled, validated `https` source links. Keep tokens and private request data out of output and logs.

The page is self-contained: inline CSS and JS from `src/site_assets.py`, with no external fonts, scripts, or CDNs. It includes light/dark themes, use-case tabs, podium rings, top-10 bars, a score histogram, searchable and sortable tables, and an SVG history trend. Without JavaScript, every board stays visible and readable. Motion respects `prefers-reduced-motion`.

## 10. GitHub Actions and GitHub Pages

Use one workflow, for example `.github/workflows/refresh.yml`, with:

- `schedule` at `0 0 1,15 * *` UTC (twice monthly, not every 14 days) and `workflow_dispatch`.
- A supported Python version; install pinned dependencies from `requirements.txt`.
- A read-only fetch/scoring/test stage, then a publish stage gated on all validation passing.
- GitHub Pages artifact deployment using the official [`configure-pages`](https://github.com/actions/configure-pages), [`upload-pages-artifact`](https://github.com/actions/upload-pages-artifact), and [`deploy-pages`](https://github.com/actions/deploy-pages) actions. Configure the repository's Pages source to “GitHub Actions”.
- Least-privilege permissions: `contents: read` for ordinary build steps; `pages: write` and `id-token: write` only for deployment. If the workflow persists generated history to the repository, grant `contents: write` only to that job and restrict it to the default branch.
- A concurrency group for Pages deployment so manual and scheduled runs cannot deploy out of order.
- Actions pinned to reviewed immutable SHAs (or an explicitly maintained update policy); keep `GITHUB_TOKEN` permissions minimal.
- A final summary of changed scores, skipped/failed sources, and the deployed run ID.

GitHub scheduled workflows run against the default branch and may be delayed during high load. Keep `workflow_dispatch` for an operator-triggered refresh and document manual recovery. Do not run deployment when ingestion or validation fails: the previous successful Pages deployment remains the source of truth.

If persistent trends are required, store immutable date-stamped JSON snapshots in a controlled generated-data location and deploy the same snapshots with the site. Define retention and concurrent-write handling. Do not rely solely on short-lived workflow artifacts for long-term history. A workflow that commits generated files must avoid a `push`-trigger loop and must serialize concurrent runs.

References:

- [GitHub Actions scheduled and manual workflow events](https://docs.github.com/actions/using-workflows/events-that-trigger-workflows#schedule)
- [GitHub Pages with a custom GitHub Actions workflow](https://docs.github.com/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages)
- [GitHub Pages artifact deployment](https://github.com/actions/deploy-pages)

## 11. Tests and operational checks

The implementation should add offline tests with captured, minimal fixtures for both adapters and test:

- Valid parsing, empty leaderboards, missing optional metadata, and source schema changes.
- Metric/unit conversion, score boundaries, lower-is-better metrics, and invalid/non-finite values.
- Weight sum validation, deterministic sorting/ties, zero/missing penalty, coverage threshold, and no per-model renormalization.
- Exact aliases, alias collisions, source-qualified unknown model IDs, and variant preservation.
- Fetch failure/429 behavior and the guarantee that failed runs do not overwrite last-good output.
- Escaped model names, source links, JSON validity, and consistency between rendered values and `latest.json`.

Run local generation without credentials against fixtures. A live manual refresh should be a separate smoke check, with no merge/deploy until all source mappings and outputs are reviewed. Keep secrets (if an optional Hugging Face token is needed) in GitHub Actions secrets; public sources should work without one. Never include tokens in URLs, artifacts, config, or logs.

## 12. Delivery sequence and acceptance criteria

1. **Finalize source catalog:** confirm one primary structured source per benchmark, task/version/split, metric/unit/direction, verification policy, licensing, and evidence URL. Disable unresolved config entries; correct the CodeSOTA host and key mappings.
2. **Implement and test adapters:** obtain reproducible raw observations from fixtures and validate any live-source schema before enabling scheduled runs.
3. **Implement scoring and static rendering:** validate weights and metrics; publish transparent scores, coverage, missing data, verification, and provenance.
4. **Add workflow and Pages setup:** test manual deployment first, then enable twice-monthly refresh after permissions, concurrency, failure preservation, and source-rate behavior are proven.
5. **Operate the catalog:** review upstream benchmark/source changes periodically. Benchmark replacement is a reviewed config/methodology change, not an automatic name-based swap. Keep old snapshots and annotate version breaks.

The initial release is ready when a clean/manual run produces a reproducible snapshot and static site, all enabled sources have valid mapped observations, failed ingestion cannot publish partial or fabricated results, score calculations pass fixture tests, and an independent reviewer can trace every displayed score and understand the missing-data and normalization policies.

## 13. Primary references

- Hugging Face: [Leaderboard data guide](https://huggingface.co/docs/hub/leaderboard-data-guide), [evaluation results and schema](https://huggingface.co/docs/hub/eval-results), [Python Hub API](https://huggingface.co/docs/huggingface_hub/package_reference/hf_api#huggingface_hub.HfApi.get_dataset_leaderboard).
- SWE-bench: [project and evaluation documentation](https://github.com/SWE-bench/SWE-bench), [structured leaderboard export](https://github.com/SWE-bench/swe-bench.github.io/blob/master/data/leaderboards.json).
- CodeSOTA: [live task API](https://www.codesota.com/api/tasks), [registry and data schema](https://github.com/kwikiel/codesota.com/tree/main/registry), [license and attribution](https://github.com/kwikiel/codesota.com/blob/main/registry/README.md#licence--cc-by-40).
- Candidate benchmark maintainer sources: [Spider 2](https://github.com/xlang-ai/Spider2), [Berkeley Function-Calling Leaderboard](https://github.com/gorilla-llm/gorilla/tree/main/berkeley-function-call-leaderboard), [NVIDIA RULER](https://github.com/NVIDIA/RULER), [BullshitBench](https://github.com/petergpt/bullshit-benchmark), [Open LLM Leaderboard results](https://huggingface.co/datasets/open-llm-leaderboard/results/), and [archived Open LLM Leaderboard results](https://huggingface.co/datasets/open-llm-leaderboard-old/results).
- GitHub: [scheduled/manual workflow events](https://docs.github.com/actions/using-workflows/events-that-trigger-workflows#schedule), [Pages custom workflows](https://docs.github.com/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages).
