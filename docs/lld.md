# Anti-Maxing AI Leaderboard — Low-Level Design

## 1. Purpose and Core Principles

The Anti-Maxing AI Leaderboard is a reproducible, static dashboard that ranks **versioned AI models** across multiple independent, maintainer-run benchmarks rather than relying on the single cherry-picked benchmark where a model provider scores highest.

### Core Design Decisions

1. **Multi-benchmark anti-cherry-picking aggregation:** No category may depend on a single benchmark or a single evaluation paradigm (for example, relying solely on SWE-bench Verified for coding). Each category combines orthogonal benchmarks covering distinct failure modes and sub-domains.
2. **Benchmark depth over model breadth:** The goal is to maximize the number of independent benchmarks covering popular, actively used versioned models—not to maximize the total number of models listed with sparse single-benchmark coverage.
3. **Versioned model identity:** Distinct model versions (e.g., minor/major releases) are ranked as separate entries so regressions or improvements between versions remain visible. Unversioned rolling aliases are excluded unless pinned upstream to a concrete release.
4. **Rolling 2-year (730-day) freshness cutoff:** Benchmarks, model evaluations, and persisted repository history older than 2 years are excluded and deleted from the repository to prevent benchmark saturation, stale comparisons, and repository bloat.
5. **Maintainer-updated, openly licensed structured feeds only:** Data is ingested exclusively from documented, machine-readable files or APIs (Parquet, JSON, JSONL, CSV, YAML, or structured ZIP archives) published under clear open licenses permitting public redistribution with attribution. HTML scraping and unlicensed or proprietary-ToS feeds are prohibited.
6. **Fail-closed, reproducible refreshes:** Every source is pinned to an immutable revision (commit SHA or explicit artifact version) at the start of a run. Any fetch error, schema drift, out-of-range value, or empty feed aborts the run and preserves the last valid deployment.
7. **Fixed-denominator scoring without per-model renormalization:** Missing observations receive an explicit penalty rather than being omitted from a model's denominator, preventing a model tested on one favorable benchmark from outranking a broadly evaluated model.
8. **Honest framing:** Outputs are presented as a **benchmark aggregate**, not proof that a model does or does not benchmark-max. Public benchmark scores cannot detect training contamination or establish generalization on their own.

---

## 2. Category Taxonomy

Benchmarks are organized into three top-level categories matching real-world evaluation needs:

| Category | Key | Scope | Aggregation Structure |
|---|---|---|---|
| **Coding** | `coding` | Frontend/UI engineering, backend/agentic software engineering, multi-language code editing, and strategic/interactive game coding combined. | Single combined board over overlapping LLM cohorts plus per-subcategory boards (`frontend`, `backend`, `gaming`). |
| **Visual** | `visual` | 2D art & UX graphics, video generation/editing, and 3D assets for gaming and mechanical CAD. | Modality-track boards (`image`, `video`, `three_d`) as primary views, plus a combined board that ranks only unified multimodal models spanning multiple visual tracks. |
| **Hallucination Resistance** | `hallucination` | Document/source faithfulness, instruction faithfulness, recognizing and pushing back on nonsense, and refusing to fabricate facts or tool calls. | Single combined board over overlapping LLM cohorts plus per-subcategory boards (`grounded`, `pushback`, `non_fabrication`). |

### Rationale for Visual Modality Tracks

Unlike Coding and Hallucination Resistance—where general-purpose LLMs overlap heavily across sub-domains—visual generative models are largely specialized by modality (image models do not generate video or mechanical STEP CAD assemblies, and 3D generators do not edit 2D imagery). Requiring 80% combined coverage across Image + Video + 3D yields zero eligible models on the combined board. Therefore:

- Each visual subcategory (`image`, `video`, `three_d`) must combine multiple orthogonal benchmarks where available (e.g., Text-to-Image + Image Edit; Text-to-Video + Image-to-Video + Video Edit; Gaming/Object 3D + Mechanical CAD) and acts as a first-class ranked board.
- The combined `visual` board remains active with the same fixed-denominator eligibility rule so that unified multimodal models automatically become eligible as cross-modal visual models emerge, while the UI defaults to the first subcategory board with eligible rankings when the combined board is empty.

---

## 3. Benchmark Selection Criteria

A benchmark source must pass **every** gate below to be enabled in `config.yaml`:

1. **Anti-cherry-picking orthogonality:** Measures a distinct capability slice within its category (not a near-duplicate wrapper around an already-enabled benchmark) and resists trivial gaming via a single prompt style or single programming language.
2. **Active maintainer updates:** The benchmark maintainer regularly evaluates and publishes newly released popular/frontier models without relying solely on unverified vendor self-reports. Sources that have not added new model evaluations within the active maintenance window (6 months) are flagged for review and disabled if abandoned.
3. **Rolling 2-year cutoff:** The benchmark's active task set or versioned release cycle must be within 2 years of the current run (either introduced within 2 years or actively refreshed with rolling/versioned task sets to resist pretraining contamination). Static legacy benchmarks older than 2 years are disqualified.
4. **Popular-model overlap:** Must cover a substantial cohort of widely adopted proprietary and open-weight versioned models (target: ≥ 30 active models, with strong overlap against other enabled benchmarks in the same category/track so models can reach the 80% coverage threshold).
5. **Clear permissive redistribution license:** The published leaderboard data itself (not merely the evaluation harness code) must carry an explicit license allowing automated ingestion and public redistribution on a static website (e.g., CC BY 4.0, MIT, Apache-2.0, ODC-BY). Non-commercial (`CC BY-NC`), unlicensed, or proprietary-ToS sources are rejected.
6. **Efficient, deterministic machine-readable fetch:** Data must be fetchable without authentication (or with an optional public token for higher rate limits) as a compact structured file (Parquet, JSON, JSONL, CSV, YAML, or single ZIP archive) pinned to an immutable commit SHA or explicit artifact version. Sources requiring browser scraping, fragile Next.js hydration parsing, or hundreds of unbatched requests are rejected unless concurrency is bounded and schema-validated.
7. **Explicit normalization contract:** Metric semantics, scale, bounds, direction (`higher_is_better` or `lower_is_better`), and evaluation protocol must be documented upstream so values map deterministically onto `0–100` without guessing units.

---

## 4. Benchmark Source Evaluation Registry

This registry records the researched sources across all three categories, their operational characteristics, and why each was selected or rejected.

### 4.1 Coding Benchmarks

#### Selected Sources

| Benchmark | Subcategory | Upstream Feed & Fetch Format | Models Covered | Update Cadence | License & Attribution | Normalization | Selection Rationale |
|---|---|---|---|---|---|---|---|
| **LMArena WebDev** | `frontend` | HF dataset `lmarena-ai/leaderboard-dataset`, `webdev/latest-*.parquet` (`hf_file`, SHA-pinned, 1 request) | ~50+ active web-coding configs in latest split | Weekly to monthly rolling drops | CC BY 4.0 (attribute LMArena) | `relative` (`rating`, higher is better; Bradley-Terry Elo rescaled 0–100 within snapshot) | Best openly licensed signal for end-to-end frontend/UI web app generation via blind human preference; high overlap with frontier models. |
| **LMArena Agent** | `backend` | HF dataset `lmarena-ai/leaderboard-dataset`, `agent/latest-*.parquet` (`hf_file`, SHA-pinned, 1 request) | ~50–70 active agentic model configs | Weekly to monthly rolling drops | CC BY 4.0 (attribute LMArena) | `relative` (`score`, higher is better; relative task-outcome effect) | Evaluates real multi-step agent sessions rather than static synthetic prompts; shares the exact model cohort with WebDev. |
| **GameBench 2** | `gaming` | HF dataset `DuelLab/gamebench-2-results`, `leaderboard/overall.json` (`hf_file`, SHA-pinned, 1 request; filter `eligibility_flag: true`) | 100+ model configurations | Periodic immutable release snapshots | CC BY 4.0 (attribute DuelLab) | `percent` (`score` in 0–100, higher is better; relative expected points) | Operator-run multi-game round-robin testing strategic reasoning and game-playing code performance; open JSON mirror with wide frontier coverage. |
| **LiveBench Coding / Agentic** | `backend` | Static CSV/JSON exports on `livebench.ai` (`export` allowlisted host, explicit snapshot version, 1 request) | ~36–45+ active frontier & open-weight models | Rolling versioned releases (LiveBench 2.0 Linux sandbox tasks) | CC BY 4.0 (attribute LiveBench, link `livebench.ai`) | `percent` (0–100 objective pass rate, higher is better) | Contamination-resistant coding & repository bug-fixing with objective automated grading (no LLM-judge bias); complements human-preference Arena ratings. |
| **Terminal-Bench 2.0 (via Epoch AI Hub)** | `backend` | `https://epoch.ai/data/benchmark_data.zip` (`export` structured CSV-in-ZIP, explicit snapshot hash, 1 request; upstream harness `harbor-framework`, Apache-2.0) | ~40–60 frontier & open-weight model runs | Regularly refreshed as frontier models release | CC BY 4.0 (attribute Epoch AI & Terminal-Bench) | `fraction` or `percent` (resolution rate, higher is better) | Tests real containerized terminal, sysadmin, and engineering workflows; Epoch AI's CC BY bundle provides clean structured CSV access without scraping `tbench.ai`. |

#### Rejected Sources (Coding)

| Candidate Source | Models / Cadence | License / Fetch Issue | Rejection Reason |
|---|---|---|---|
| **SWE-bench Verified (`SWE-bench/swe-bench.github.io`, `data/leaderboards.json`)** | ~50–70 entries; periodic PR merges | Website data repo is **CC BY-NC 4.0** (non-commercial restriction) | Violates permissive license gate; Python-only repository slice; heavily targeted by provider cherry-picking and scaffold tuning; contamination risk on static issue set. |
| **SWE-bench Verified via CodeSOTA (`kwikiel/codesota.com`)** | 81 historical rows; registry stopped updating this cohort | CC BY 4.0 | Stale model cohort with zero overlap against current frontier models on active boards. |
| **SWE-rebench (`nebius/SWE-rebench-leaderboard`)** | Continuously refreshed tasks | CC BY 4.0 (tasks dataset) | Hugging Face repository distributes *task instances* (Parquet) rather than a verified, single-file model leaderboard score table. Re-evaluate if Nebius publishes a commit-pinned score Parquet/JSON feed. |
| **Aider Polyglot (`Aider-AI/aider`, `aider/website/_data/polyglot_leaderboard.yml`)** | ~69 entries; updates stalled | Apache-2.0 | Strong 6-language code-editing benchmark, but upstream leaderboard maintenance stopped beyond the 6-month active-refresh gate, causing cohort drift against newly released frontier models. Re-evaluate if active maintenance resumes. |
| **LiveCodeBench (`LiveCodeBench/livecodebench.github.io`)** | ~40–45 models per version | Code MIT, site CC BY-SA 4.0 | Problem collection window in `release_v6` froze and official leaderboard refreshes lag new frontier releases; narrowly measures competitive programming algorithms rather than real-world software engineering. |
| **BigCodeBench (`bigcode/bigcodebench-leaderboard`)** | Large open/closed pool | Open research terms; fragmented per-model JSON files | Function-level Python completion only; relies heavily on community PR submissions mixing verification states; high per-model fetch fan-out. |
| **BaxBench (`logic-star-ai/baxbench`)** | Dozens of backend models | **No explicit license** on published results repo | Fails license gate despite strong secure-backend methodology. |
| **ArtifactsBench (`Tencent-Hunyuan/ArtifactsBenchmark`)** | Dozens of frontend models | **No explicit license** on results repo | Fails license gate; MLLM-as-a-judge frontend scope overlaps with LMArena WebDev. |
| **DesignArena (`designarena.ai`)** | Active crowdsourced frontend/UI rankings | Proprietary platform; API endpoints block programmatic export | No openly licensed machine-readable data feed. |
| **Kaggle Game Arena (`kaggle.com/benchmarks`)** | Active multi-game Elo ratings | Apache-2.0 platform; requires authenticated Kaggle CLI/API | Requires account credentials for programmatic download; GameBench 2 provides an unauthenticated CC BY 4.0 JSON mirror with broader model coverage (100+). |
| **Artificial Analysis Coding Index** | Hundreds of endpoints; continuous | Proprietary ToS restricting external public redistribution | Fails license gate; free API tier prohibits unlicensed public redistribution. |
| **HumanEval / MBPP / Spider 1.0** | Legacy cohorts | Various | Exceed the rolling 2-year cutoff; saturated and contaminated in pretraining data. |

---

### 4.2 Visual Benchmarks

#### Selected Sources

| Benchmark | Subcategory | Upstream Feed & Fetch Format | Models Covered | Update Cadence | License & Attribution | Normalization | Selection Rationale |
|---|---|---|---|---|---|---|---|
| **LMArena Text-to-Image** | `image` (2D Art & UX) | HF dataset `lmarena-ai/leaderboard-dataset`, `text_to_image/latest-*.parquet` (`hf_file`, SHA-pinned, 1 request) | ~60+ active image models | Weekly to monthly | CC BY 4.0 (attribute LMArena) | `relative` (`rating`, higher is better) | Broadest actively maintained blind human-preference benchmark for 2D visual generation. |
| **LMArena Image Edit** | `image` (2D Art & UX) | HF dataset `lmarena-ai/leaderboard-dataset`, `image_edit/latest-*.parquet` (`hf_file`, SHA-pinned, 1 request) | ~40+ active image-editing models | Weekly to monthly | CC BY 4.0 (attribute LMArena) | `relative` (`rating`, higher is better) | Complements pure generation by testing prompt fidelity, layout preservation, and iterative UX/asset editing on overlapping image models. |
| **LMArena Text-to-Video** | `video` | HF dataset `lmarena-ai/leaderboard-dataset`, `text_to_video/latest-*.parquet` (`hf_file`, SHA-pinned, 1 request) | ~50+ active video models | Weekly to monthly | CC BY 4.0 (attribute LMArena) | `relative` (`rating`, higher is better) | Primary openly licensed human-preference benchmark for text-to-video synthesis. |
| **LMArena Image-to-Video** | `video` | HF dataset `lmarena-ai/leaderboard-dataset`, `image_to_video/latest-*.parquet` (`hf_file`, SHA-pinned, 1 request) | ~50+ active video models | Weekly to monthly | CC BY 4.0 (attribute LMArena) | `relative` (`rating`, higher is better) | Evaluates temporal coherence and reference-frame faithfulness across the same video model cohort. |
| **LMArena Video Edit** | `video` | HF dataset `lmarena-ai/leaderboard-dataset`, `video_edit/latest-*.parquet` (`hf_file`, SHA-pinned, 1 request) | ~50–55 active video models | Weekly to monthly | CC BY 4.0 (attribute LMArena) | `relative` (`rating`, higher is better) | Adds controlled video manipulation fidelity alongside pure generation, preventing single-task optimization. |
| **Hi3DEval** | `three_d` (Gaming / Object 3D) | HF Space `3DTopia/3DGen-Leaderboard`, `leaderboards/object_hi3deval.csv` (`hf_file`, SHA-pinned, 1 request) | ~30 text-to-3D & image-to-3D models | Ad-hoc research drops | MIT (attribute 3DTopia / Hi3DEval) | `bounded` (`Overall` in `[0, 22]`, higher is better) | Only MIT-licensed structured 3D mesh/texture leaderboard covering geometry plausibility, texture quality, coherence, and prompt alignment. Legacy baseline rows older than 2 years must be filtered out; disable if Space becomes inactive beyond the maintenance window. |
| **CADGenBench** | `three_d` (Mechanical CAD) | HF dataset `HuggingAI4Engineering/cadgenbench-submissions`, `results.jsonl` (`hf_file`, SHA-pinned, 1 request; filter `status: completed`) | Growing cohort of CAD & multimodal models (81 STEP/BREP fixtures) | Rolling server-side Space evaluations | CC BY 4.0 (attribute HuggingAI4Engineering / CADGenBench; input data ODC-BY) | `fraction` (`aggregate_score` in `[0, 1]`, higher is better) | Directly evaluates 3D mechanical CAD generation (from engineering drawings) and editing of valid STEP/BREP solids via deterministic geometry/topology checks rather than visual rendering alone. Verify live `submission_name` vs `model` field consistency before enabling. |

#### Rejected Sources (Visual)

| Candidate Source | Models / Cadence | License / Fetch Issue | Rejection Reason |
|---|---|---|---|
| **VBench / VBench-2.0 (`Vchitect/VBench_Leaderboard`)** | ~360+ video entries; community submissions | MIT Space; Gradio upload archive workflow | Strong intrinsic faithfulness metrics (physics, commonsense, human fidelity), but leaderboard rows rely primarily on self-reported community ZIP submissions without an independently verified single-file score export. Re-evaluate if maintainers publish a verified-only structured table. |
| **DesignArena (UX Graphics, Images, 3D Assets)** | Active crowdsourced rankings | Proprietary platform; restricted API | No openly licensed machine-readable leaderboard export. |
| **Artificial Analysis Image & Video Arenas** | Broad coverage; continuous | Proprietary ToS | Prohibits unlicensed external redistribution. |
| **BlenderGym / BlenderWorld (`richard-guyunqi/BlenderGym-Open`)** | Paper benchmark snapshots | Research code/data; no live leaderboard feed | No regularly updated, maintainer-run public results table covering new releases. |
| **Legacy visual suites (COCO FID, GenEval, VBench v1)** | Static research baselines | Various | Exceed the rolling 2-year cutoff and fail to capture modern prompt adherence, editing, or physical faithfulness. |

---

### 4.3 Hallucination Resistance Benchmarks

#### Selected Sources

| Benchmark | Subcategory | Upstream Feed & Fetch Format | Models Covered | Update Cadence | License & Attribution | Normalization | Selection Rationale |
|---|---|---|---|---|---|---|---|
| **Vectara Hallucination Leaderboard (HHEM)** | `grounded` | HF dataset `vectara/results`, `<org>/<model>/results_<timestamp>.json` (`hf_results`, SHA-pinned, bounded concurrent fetch) | ~117 models | Regular periodic drops for major releases | Apache-2.0 (attribute Vectara) | `percent` (`factual_consistency_rate` in 0–100, higher is better) | Maintainer-run evaluation of document faithfulness on identical summarization inputs; timestamps in filenames allow strict 2-year filtering. Answer rate should be surfaced in evidence metadata to expose trivial-refusal gaming. |
| **BullshitBench (v2)** | `pushback` | GitHub `petergpt/bullshit-benchmark`, `data/latest/leaderboard.csv` (`github`, SHA-pinned, 1 request) | ~80+ base models (~260+ effort variants) | Continuous catch-up queue & weekly commits | MIT (attribute BullshitBench / Peter Gostev) | `bounded` (`avg_score` in `[0, 2]`, higher is better) | Maintainer-run evaluation across 100 nonsensical prompts in 5 domains (Software, Finance, Legal, Medical, Physics); directly tests resistance to confabulating answers to invalid premises. |
| **LMArena Agent Tool Hallucination** | `non_fabrication` | HF dataset `lmarena-ai/leaderboard-dataset`, `agent_tool_hallucination/latest-*.parquet` (`hf_file`, SHA-pinned, 1 request) | ~68 active frontier models | Weekly to monthly | CC BY 4.0 (attribute LMArena) | `relative` (or bounded/percent per verified schema, higher = fewer fabricated tool calls) | Measures real-world tool-call fabrication in live agentic sessions and overlaps heavily with the frontier Coding cohort, closing the freshness lag of slower-updating hallucination boards. |
| **SimpleQA Verified (via Epoch AI Hub)** | `non_fabrication` | `https://epoch.ai/data/benchmark_data.zip` (`export` structured CSV-in-ZIP, 1 request; upstream dataset `google/simpleqa-verified`, MIT) | ~40+ frontier & open-weight models | Regularly updated by Epoch AI | CC BY 4.0 (attribute Epoch AI & Google DeepMind) | `fraction` or `percent` (0–100, higher is better) | Curated 1,000-prompt short-form factuality benchmark measuring parametric calibration and non-fabrication without label noise from original SimpleQA. |
| **LiveBench Instruction Following** | `grounded` | Static CSV/JSON exports on `livebench.ai` (`export` allowlisted host, 1 request) | ~40+ active frontier & open-weight models | Rolling versioned releases | CC BY 4.0 (attribute LiveBench, link `livebench.ai`) | `percent` (0–100 verifiable constraint compliance, higher is better) | Directly covers instruction faithfulness using deterministic, contamination-free constraint verifiers. |

#### Rejected Sources (Hallucination Resistance)

| Candidate Source | Models / Cadence | License / Fetch Issue | Rejection Reason |
|---|---|---|---|
| **FACTS Grounding / FACTS Benchmark Suite (direct Kaggle feed)** | Dozens of frontier models; active | Dataset CC BY 4.0; live scores hosted on Kaggle requiring auth | Strong long-form grounding methodology, but lacks an unauthenticated commit-pinned static leaderboard file. Re-evaluate if mirrored in a CC BY flat-file hub. |
| **Artificial Analysis AA-Omniscience** | Broad frontier coverage; continuous | Proprietary ToS | Strong hallucination-vs-abstention index (`-100` to `100`), but Terms of Service prohibit unlicensed public redistribution. |
| **TruthfulQA (`sylinrl/TruthfulQA`)** | Legacy cohorts | Apache-2.0 | Exceeds the rolling 2-year cutoff; heavily saturated and memorized in pretraining corpora. |
| **AbstentionBench (`facebookresearch/AbstentionBench`)** | Fixed paper cohort | Open research repo | Static CSV snapshot (`analysis/abstention_performance.csv`); not maintained as new models release. |
| **IFBench (`allenai/IFBench`)** | Emerging Hub `eval.yaml` entries | Open dataset/harness | Lacks a single, regularly maintainer-updated verified leaderboard export with broad frontier coverage. |
| **Confabulations (`lechmazur/confabulations`)** | Small static cohort | **No license**; stale | Fails both license and active-maintenance gates. |
| **CodeSOTA hallucination entries & Archived Open LLM Leaderboard** | Sparse / archived | CC BY 4.0 / open | Too few rows for reliable coverage or permanently archived (> 2-year cutoff). |

---

## 5. Model Selection Criteria and Identity Policy

Because the objective is **maximum benchmark depth for popular versioned models** rather than listing every model ever benchmarked once, model inclusion and canonicalization follow strict deterministic rules.

### 5.1 Inclusion and Eligibility Criteria

| Tier | Rule | Visibility & Persistence |
|---|---|---|
| **Primary Ranked (Eligible)** | `weighted_coverage >= 0.80` on the board (and observed in at least 2 distinct benchmarks whenever the board has ≥ 2 enabled benchmarks), plus within the 2-year freshness cutoff. | Ranked in podium, charts, primary table, `latest.json`, and persisted history snapshots. |
| **Watchlist (Pending Coverage)** | Popular/newly released versioned model with `observed_count >= 2` (or `weighted_coverage >= 0.50` on a 2-benchmark board) that has not yet reached `0.80` coverage. | Shown visibly flagged as `unranked` below eligible models in `latest.json` and the table; excluded from podium, histogram, and history leader trends. |
| **Excluded (Pruned Long Tail)** | Single-benchmark models (`observed_count == 1` on any multi-benchmark board), unversioned rolling aliases, legacy models exceeding the 2-year cutoff, or unverified rows when `require_verified: true`. | Dropped after scoring and omitted from `latest.json`, rendered HTML, and `docs/data/history/` to eliminate visual noise and repository bloat. |

### 5.2 Model Cohort Selection and Rejection Record

| Model Class | Examples (Illustrative Patterns) | Decision | Rationale |
|---|---|---|---|
| **Versioned frontier proprietary releases** | Specific numbered versions from major labs (e.g., `claude-opus-5.5`, `claude-sonnet-5.5`, `gpt-6.3-astra`, `gemini-4-neon`, `gemini-4-carbon`) | **Selected** | Highest multi-benchmark overlap across independent maintainers; explicit version tags allow accurate longitudinal comparison. |
| **Versioned widely adopted open-weight releases** | Major versioned open-weight lines (e.g., `deepseek-v4.1-flash`, `glm-5.4`, `qwen-*`, `flux.2-[pro]`, `hunyuan3d-2.5`) | **Selected** | Widely benchmarked across coding, visual, and hallucination suites; provides transparent open-vs-closed baselines. |
| **Reasoning-effort / serving variants of the same version** | `model@reasoning=high`, `model-low`, `model:thinking`, `model-fp8`, `model-YYYYMMDD` | **Collapsed to base version (best-of-N recorded)** | Avoids cluttering rankings with 5–6 near-identical rows per model while preserving full transparency: the winning variant's exact `model_id_as_reported` and `variants_considered` count are displayed in evidence chips. |
| **Unversioned rolling aliases** | `chatgpt-latest`, `chatgpt-image-latest`, `gemini-flash`, `claude-opus` | **Rejected** | Silently change weights underneath the same name, breaking reproducibility and version-to-version comparisons. |
| **Legacy models older than 2 years** | Pre-cutoff generations (e.g., `gpt-4-turbo`, `claude-3-opus`, `dall-e-3`, `dreamfusion`) | **Rejected** | Outside the rolling 2-year cutoff; retain no alias entries for retired models in `config.yaml`. |
| **Single-benchmark fine-tunes, ablations, or niche checkpoints** | One-off community fine-tunes or research baselines appearing in only one source | **Rejected (Pruned)** | Violates benchmark-depth-first design; adds zero cross-benchmark anti-cherry-picking signal while bloating tables and history JSONs. |
| **Unverified self-reported rows (where verification is required)** | Unverified community/vendor submissions on mixed-trust sources | **Rejected** | Prevents unvalidated vendor marketing numbers from distorting independent aggregate rankings. |

### 5.3 Deterministic Model Matching (`src/models.py`)

With `system.model_matching: normalized`, raw upstream IDs are mapped to a canonical versioned key without fuzzy matching:

1. Check exact match in reviewed `model_aliases` from `config.yaml`.
2. Strip packaging tokens only:
   - Reasoning-effort suffix (`@reasoning=...`)
   - Serving/routing tags (`:free`, `:thinking`, `:beta`, `:exacto`, `:nitro`, `:floor`, `:<digits>`)
   - Parenthetical qualifiers (`(...)`)
   - Provider/org prefix (`org/model` → `model`)
   - Snapshot date suffixes (`-YYYYMMDD`, `-YYYY-MM-DD`, `-YYYY-MM`)
   - Trailing mode/quantization tokens (`-minimal`, `-low`, `-medium`, `-high`, `-xhigh`, `-thinking`, `-reasoning`, `-non-reasoning`, `-fp8`, `-instruct`, `-webdev`). Tokens that denote distinct model tiers (`max`, `pro`, `mini`, `flash`, `lite`, `opus`, `sonnet`, `haiku`) are deliberately preserved.
3. Canonicalize case, whitespace/underscores to hyphens, and version separators (`4-5` → `4.5`, `4p5` → `4.5`), while preserving parameter-size tokens (`27b`, `501b`).
4. Apply reviewed `model_aliases` again to the normalized key.
5. If multiple variants of one canonical model appear in the same benchmark, retain the highest-scoring variant (deterministic tie-break on reported ID) and record `variants_considered` and `model_id_as_reported` for provenance. In `exact` mode, conflicting duplicates fail the run.

---

## 6. Rolling 2-Year (730-Day) Cutoff and Anti-Bloat Lifecycle

The 2-year cutoff (`system.retention_days: 730`) is enforced across three layers so neither benchmark methodology nor repository storage accumulates stale bloat:

1. **Benchmark catalog layer:**
   - Every benchmark entry in `config.yaml` declares `introduced_or_refreshed` (or a rolling release policy) and is audited against the 730-day window.
   - Benchmarks whose underlying task set is static and older than 730 days, or whose maintainer has stopped publishing evaluations for new models, are removed from `config.yaml` rather than left disabled indefinitely. Their rejection rationale lives concisely in Section 4 of this document.
2. **Observation & model layer:**
   - Adapters extract per-row `evaluation_date` or `release_date` whenever the upstream source provides it (e.g., `hf_results` filename timestamps, Epoch AI `Version release date`, LMArena snapshot dates).
   - During scoring, any observation whose date is strictly older than `run_time - 730 days` is excluded before bounds computation and ranking.
   - Reviewed `model_aliases` in `config.yaml` are pruned periodically to remove models that have aged past the 2-year window.
3. **Repository history & artifact layer:**
   - `docs/index.html` and `docs/data/latest.json` are built into an ephemeral `build/site/` directory during CI and deployed directly via GitHub Pages artifacts—they are **never** committed to git.
   - Only compact date-stamped history snapshots (`docs/data/history/<run_id>.json`) are committed to the default branch to power trend charts.
   - **Automatic history deletion:** On every refresh, `src/history.py` filters out prior records whose `generated_at` timestamp is older than `now - 730 days` and writes only the retained window into `build/site/data/history/`. The `persist-history` CI job synchronizes `docs/data/history/` against that pruned set (deleting expired JSON files via `git rm`), ensuring old data is actively removed from the repository.
   - **Compact snapshot schema:** Each history file stores only eligible model scores and active epoch definitions (not pruned single-benchmark models or raw source payloads). At twice-monthly refresh cadence (`0 0 1,15 * *`), steady-state history is bounded to ~48 small files.

---

## 7. System Architecture

The system is a self-contained Python batch pipeline with four strict boundaries and zero runtime backend:

```text
config.yaml                  # Declarative sources, categories, subcategories, weights, cutoff & aliases
requirements.txt             # Pinned dependencies (PyYAML, pyarrow, pytest)
src/
  main.py                    # CLI orchestrator: load config -> collect -> score -> history -> render -> summary
  config.py                  # Fail-closed YAML parser & schema/weight/URL/cutoff validator
  models.py                  # Deterministic version-preserving model_key normalizer
  scoring.py                 # Scale normalization, 2-year observation filtering, fixed-denominator ranking & pruning
  history.py                 # Immutable snapshot creation, 730-day pruning, epoch & version-break detection
  render.py                  # Atomic HTML + latest.json static site builder
  site_assets.py             # Self-contained inline CSS & progressive-enhancement JS (zero external CDNs)
  summary.py                 # Escaped Markdown job summary for GITHUB_STEP_SUMMARY
  sources/
    base.py                  # RawScore contract, HTTPS-only bounded retry/429 HTTP client, revision-keyed Cache
    hf_file.py               # SHA-pinned Hugging Face dataset/Space Parquet, JSON, JSONL, CSV file adapter
    hf_results.py            # SHA-pinned Hugging Face per-model JSON directory adapter (bounded thread pool)
    github_file.py           # SHA-pinned GitHub raw JSON, CSV, YAML file adapter
    export.py                # Allowlisted HTTPS JSON/CSV/ZIP structured export adapter with explicit version
    huggingface.py           # Official Hub /leaderboard API adapter
    codesota.py              # SHA-pinned CodeSOTA registry adapter
tests/
  fixtures/                  # Minimal offline fixtures for every adapter and edge case
  test_pipeline.py           # Offline unit and integration test suite
docs/
  lld.md                     # This design document
  data/history/*.json        # Rolling <=730-day history snapshots (auto-pruned in CI)
.github/workflows/
  refresh.yml                # Scheduled twice-monthly & manual build, test, Pages deploy, and history sync
```

### Dependency Discipline

- Standard library HTTP (`urllib.request`), `csv`, `json`, `zipfile`, and `html` handle networking, parsing, and rendering without introducing `pandas` or heavy web frameworks.
- `pyarrow` is pinned solely for Parquet decoding (`lmarena-ai/leaderboard-dataset`), `PyYAML` for `config.yaml` and YAML benchmark feeds (e.g., Aider Polyglot), and `pytest` for offline tests.
- No generic HTML scraper adapter exists; sources without a structured machine-readable feed are rejected at catalog review time.

---

## 8. Configuration and Data Contracts

### 8.1 Configuration Schema (`config.yaml`)

`src/config.py` validates configuration strictly and fails closed on any ambiguity:

- **`system`**: `update_frequency` (`twice-monthly`), `missing_score_penalty` (`0.0`, range `0–100`), `minimum_weighted_coverage` (`0.8`, range `0–1`), `model_matching` (`normalized` or `exact`), `retention_days` (`730`), `min_watchlist_benchmarks` (`2`), and `release_stage` (`alpha` or `stable`; default `stable`).
- **`sources`**: Only allowlisted adapter types (`hf_file`, `hf_results`, `github`, `export`, `huggingface`, `codesota`) with `https://` URLs and explicit `allowed_hosts` for `export`.
- **`use_cases`**: Each category defines `name`, `description`, `subcategories`, and `benchmarks`.
  - Enabled benchmark weights within each use case must sum to `1.0` within `1e-6`. Weights are never silently renormalized on invalid config.
  - Disabled or deprecated benchmarks contribute zero weight; deprecated benchmarks cannot be enabled.
- **Per-benchmark required metadata**: `source`, `subcategory`, `dataset_id`, `metric`, `weight`, `protocol`, `docs_url` (HTTPS), `license`, `score: {scale, direction, min, max}`, and source-specific coordinates (`repo`, `repo_type`, `ref`, `path`, `export_format`, `model_field`, `value_field`, optional `date_field`, `rows_field`, `row_filter`, `archive_member`).
- **`model_aliases`**: Exact reviewed mappings checked for collisions at load time.

### 8.2 Provenance Contracts

Every adapter produces immutable `RawScore` observations:

```text
RawScore {
  source, source_record_id, source_revision, fetched_at,
  model_id, benchmark_key, source_dataset_id, task_id,
  metric, raw_value, raw_unit, evaluation_date,
  verification_status, evaluation_protocol, result_url
}
```

Normalization produces `NormalizedScore` records without mutating raw values:

```text
NormalizedScore {
  raw_score_ref, canonical_model_id,
  normalized_score_0_to_100, normalization_rule_id
}
```

Every published `latest.json` snapshot records `run_id`, `generated_at`, `config_hash` (SHA-256), `app_revision` (git SHA), per-source `source_revisions`, `source_status`, `cache_hits`, `benchmark_coverage`, `method`, `history`, `benchmarks`, and `use_cases`.

---

## 9. Ingestion, Efficiency, and Failure Handling

1. **Revision pinning:** Every adapter resolves the upstream branch/ref to an immutable 40-character commit SHA (GitHub Commits API or HF revision API) or explicit artifact version once at run start, and fetches all files from that exact revision.
2. **Fetch efficiency:**
   - Single-file feeds (`hf_file` Parquet/JSON/CSV, `github` CSV/YAML, `export` CSV/ZIP) require only 1 metadata call + 1 file download per benchmark, minimizing latency and rate-limit exposure.
   - Multi-file feeds (`hf_results`, e.g. `vectara/results`) resolve the dataset file tree in 1 API call, pick only the newest timestamped file per model (skipping historical files and files older than 730 days), and fetch concurrently with a bounded thread pool (`MAX_WORKERS = 8`).
   - All downloads enforce `https://`, a 30-second timeout, and a 200 MB payload cap.
3. **Resilience:** Transient 5xx, network errors, and HTTP 429 responses use bounded retries (max 5 attempts) with exponential backoff, jitter, and `Retry-After` handling (capped at 120s). Permanent 4xx errors fail immediately.
4. **Optional revision-keyed cache:** An on-disk cache keys entries on `(adapter, repo/dataset, immutable_revision, file_path/task)` so cached files can never mask a newer revision. Cache hits are recorded in `meta.cache_hits` and surfaced in the CI summary.
5. **Strict schema validation & fail-closed semantics:** Non-finite numbers (`NaN`, `Inf`), booleans masquerading as numbers, missing required fields, malformed files, or zero valid rows raise `SourceError` and exit non-zero before writing any site files.

---

## 10. Normalization, Scoring, and Comparability Epochs

### 10.1 Score Normalization

Units are never inferred from raw numeric magnitudes. Each benchmark declares one of four explicit scales:

| Scale | Raw Range | Formula (`higher_is_better`) | Formula (`lower_is_better`) | Rule ID Example |
|---|---|---|---|---|
| `fraction` | `[0, 1]` | `100 * value` | Not allowed (use `bounded`) | `fraction/higher_is_better` |
| `percent` | `[0, 100]` | `value` | Not allowed (use `bounded`) | `percent/higher_is_better` |
| `bounded` | `[min, max]` | `100 * (value - min) / (max - min)` | `100 * (max - value) / (max - min)` | `bounded[0,2]/higher_is_better` |
| `relative` | Snapshot `[lo, hi]` | `100 * (value - lo) / (hi - lo)` | `100 * (hi - value) / (hi - lo)` | `relative[lo,hi]/higher_is_better` |

- Values outside declared fixed bounds fail the run (`ScoringError`) rather than being silently clipped.
- **`relative` scale exception:** Allowed exclusively on whole-leaderboard file sources (`hf_file`, `github`) for unbounded rating systems such as Bradley-Terry / Elo arenas (`LMArena`). Because `lo` and `hi` depend on the pinned cohort in that snapshot, `relative` scores are cohort-relative and may shift when new models enter or leave the arena; the rule ID records `[lo, hi]` and the rendered methodology explicitly discloses this behavior.

### 10.2 Fixed-Denominator Weighted Scoring & Ranking

For model $m$ in board $c$ with enabled benchmarks $i$, fixed weights $w_i$ ($\sum_i w_i = 1$), normalized score $s_{m,i}$, and missing-score penalty $p$ (default `0.0`):

$$\text{score}(m, c) = \sum_i w_i \cdot \begin{cases} s_{m,i} & \text{if } (m, i) \text{ observed} \\ p & \text{otherwise} \end{cases}$$

$$\text{weighted\_coverage}(m, c) = \sum_{i \text{ observed for } m} w_i$$

- **Subcategory boards:** When a use case has at least two active subcategories, each subcategory renders its own board using the category's weights rescaled to sum to 1 within that subcategory ($w'_i = w_i / \sum_{j \in \text{sub}} w_j$), with the same eligibility threshold (`0.80`) and missing-score penalty.
- **Deterministic sorting:** Eligible models (`weighted_coverage + 1e-9 >= minimum_weighted_coverage`) always sort ahead of unranked watchlist models, ordered by `(-score, -weighted_coverage, canonical_model_id)`.

### 10.3 Comparability Epochs and Version Breaks (`src/history.py`)

Each history snapshot stores `definitions`: `method_version`, `missing_score_penalty`, `minimum_weighted_coverage`, `model_matching`, `retention_days`, `min_watchlist_benchmarks`, `release_stage`, `aliases_hash`, and the full scoring-relevant configuration of every enabled benchmark. When any definition differs from the previous retained snapshot (and `release_stage` is `stable`):

- `epoch` increments by 1;
- `version_break` is marked `true` with human-readable diff entries;
- Trend charts draw a dashed vertical marker at the break so readers never mistake a methodology or weight change for model progress.

**Alpha stage (`system.release_stage: alpha`):** Until version 1 is published, methodology, benchmarks, and weights change frequently, so epoch tracking is suspended. Snapshots are still written (trend charts keep working) and still store full `definitions`, but every record stays in epoch `1` with `version_break: false`; the site and CI summary label the run as an *alpha preview*. Alpha-era history was reset and `METHOD_VERSION` restarted at `1`. Setting `release_stage: stable` at v1 records the switch itself (`release_stage changed: 'alpha' -> 'stable'`) as the first version break, and normal epoch/version-break tracking applies from then on.

---

## 11. Static Site Output and Security

`src/render.py` builds `index.html`, `data/latest.json`, and `data/history/*.json` using atomic temp-file writes (`*.tmp` → `replace`) so a mid-render failure never leaves partial output.

- **Self-contained frontend:** All CSS and progressive-enhancement JS are inlined from `src/site_assets.py` with zero external fonts, scripts, or CDNs. Every leaderboard table and methodology section remains completely readable with JavaScript disabled, and animations respect `prefers-reduced-motion`.
- **UI views:** KPI summary cards, category tabs, subcategory sub-tabs (defaulting to the first view with eligible models), top-3 podium rings, top-10 horizontal bars, eligible-only score histogram, searchable/sortable tables with clickable provenance chips (`benchmark score · verification · best of N`), data-source revision cards, SVG leader trend chart with version-break markers, full methodology disclosures, and dynamic per-source license attributions.
- **Output safety:** Every remote string (model names, protocols, changes, source labels) is HTML-escaped via `html.escape(..., quote=True)` in HTML and Markdown-escaped in `src/summary.py`. Only validated `https://` URLs become links. Tokens and environment secrets are never logged or written to output artifacts.

---

## 12. Automation, Deployment, and Verification

### 12.1 GitHub Actions Workflow (`.github/workflows/refresh.yml`)

- **Triggers:** Default-branch pushes (ignoring `docs/data/history/**` to prevent commit loops), twice-monthly schedule (`0 0 1,15 * *` UTC), and manual `workflow_dispatch`.
- **Job isolation & least privilege:**
  1. `build` (`contents: read`): Pins all Actions to immutable commit SHAs, installs pinned `requirements.txt` in `.venv`, runs `pytest`, executes `python -m src.main --out build/site --history-dir docs/data/history`, appends a changed-score and source-status report to `$GITHUB_STEP_SUMMARY`, and uploads the Pages artifact and pruned `history` artifact.
  2. `deploy` (`pages: write`, `id-token: write`, default branch only): Runs `configure-pages` and `deploy-pages` under a serialized `pages-${{ github.ref }}` concurrency group. If `build` fails, `deploy` is skipped and the previous live site remains intact.
  3. `persist-history` (`contents: write`, default branch only, serialized `persist-history` concurrency group): Syncs `docs/data/history/` with the pruned history artifact (adding the new snapshot and removing any snapshots expired beyond the 730-day cutoff), commits with `[skip ci]`, rebases, and pushes.

### 12.2 Offline Verification (`tests/test_pipeline.py`)

All code changes are verified offline against minimal captured fixtures without live network calls or secrets:

- Config validation: weight sums, disabled/deprecated rules, HTTPS/allowlist enforcement, alias collision checks, scale/direction constraints, and 730-day cutoff config validation.
- Adapter parsing: valid payloads, nested paths, `row_filter`, empty feeds, schema drift, non-finite values, duplicate handling, and HTTP 429 / `Retry-After` / timeout behavior.
- Scoring & identity: deterministic `model_key` normalization, version preservation, best-of-N variant selection, fixed-denominator penalties, coverage eligibility, watchlist vs long-tail pruning, and 2-year observation filtering.
- History & rendering: epoch/version-break detection, 730-day snapshot pruning, HTML/Markdown escaping, safe HTTPS links, and exact consistency between rendered HTML and `data/latest.json`.

---

## 13. Primary References

- **LMArena Leaderboard Dataset (CC BY 4.0):** https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset
- **GameBench 2 Results (CC BY 4.0):** https://huggingface.co/datasets/DuelLab/gamebench-2-results
- **LiveBench (CC BY 4.0):** https://livebench.ai and https://github.com/LiveBench/LiveBench
- **Aider Polyglot Leaderboard (Apache-2.0):** https://github.com/Aider-AI/aider
- **Epoch AI Benchmark Data Hub (CC BY 4.0):** https://epoch.ai/data/ai-benchmarking-dashboard
- **Terminal-Bench / Harbor Framework (Apache-2.0):** https://github.com/harbor-framework/terminal-bench
- **Hi3DEval / 3DGen-Leaderboard (MIT):** https://huggingface.co/spaces/3DTopia/3DGen-Leaderboard
- **CADGenBench Submissions (CC BY 4.0):** https://huggingface.co/datasets/HuggingAI4Engineering/cadgenbench-submissions
- **Vectara Hallucination Leaderboard & Results (Apache-2.0):** https://github.com/vectara/hallucination-leaderboard and https://huggingface.co/datasets/vectara/results
- **BullshitBench (MIT):** https://github.com/petergpt/bullshit-benchmark
- **SimpleQA Verified (MIT):** https://huggingface.co/datasets/google/simpleqa-verified
- **CodeSOTA Registry (CC BY 4.0):** https://github.com/kwikiel/codesota.com/tree/master/registry
- **GitHub Pages Custom Workflows:** https://docs.github.com/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages
