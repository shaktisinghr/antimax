# Anti-Maxing AI Leaderboard
A reproducible, static leaderboard for comparing AI models across anti-maxing benchmarks.
**Published scoreboard:** https://shaktisinghr.github.io/antimax/
## Features
- Ranks models by category with normalized 0-100 benchmark scores. Each category has a combined board and one board per subcategory; subcategory boards reuse the category weights, rescaled within the subcategory.
- Uses fixed, documented benchmark weights, enforces a rolling 2-year (730-day) cutoff on observations and persisted history, marks rows below the weighted coverage threshold (0.8) as unranked, and prunes single-benchmark long-tail models on multi-benchmark boards.
- Matches versioned models across sources with a deterministic name normalizer and reviewed aliases. Org prefixes, dates, reasoning-effort suffixes and serving tags are stripped, unversioned rolling aliases (`*-latest`) are excluded, and there is no fuzzy matching. When several variants of one model report the same benchmark, the best one is kept and shown in the evidence ("best of N").
- Supports Hugging Face leaderboard data, CodeSOTA registry data, Hugging Face per-model results datasets, commit-pinned Hugging Face dataset/Space files (JSON, JSONL, CSV, YAML, Parquet), commit-pinned GitHub files (JSON, JSONL, CSV, YAML), and allowlisted JSON/JSONL/CSV/ZIP exports.
- Ships three categories:

  | Category | Subcategory | Source (license) |
  |---|---|---|
  | **Coding** | Frontend | [LMArena WebDev](https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset) (CC BY 4.0) |
  | | Backend & agentic | [LMArena Agent](https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset) (CC BY 4.0) |
  | | Gaming | [GameBench 2](https://huggingface.co/datasets/DuelLab/gamebench-2-results) (CC BY 4.0) |
  | **Visual** | Image | LMArena Text-to-Image and Image Edit (CC BY 4.0) |
  | | Video | LMArena Text-to-Video, Image-to-Video, and Video Edit (CC BY 4.0) |
  | | 3D | [Hi3DEval](https://huggingface.co/spaces/3DTopia/3DGen-Leaderboard) (MIT) |
  | **Hallucination Resistance** | Grounded summarization | [Vectara HHEM](https://github.com/vectara/hallucination-leaderboard) (Apache-2.0) |
  | | Pushback on nonsense | [BullshitBench](https://github.com/petergpt/bullshit-benchmark) (MIT) |
  | | Tool non-fabrication | [LMArena Agent Tool Hallucination](https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset) (CC BY 4.0) |

  Arena ratings are relative human-preference Elo scores. They are rescaled 0–100 across each snapshot (`relative` scale). Image, video and 3D models rarely overlap, so the combined Visual board usually ranks no model, and the subcategory boards are the useful view there.
- Renders a self-contained, responsive page with light/dark themes, use-case tabs, podium and bar charts, score distributions, searchable and sortable tables, and a history trend chart. It uses no external scripts, fonts, or CDNs and works without JavaScript.
- Keeps source revisions, verification status, result links, and benchmark metadata visible with each result.
- Publishes machine-readable snapshots at `data/latest.json` and date-stamped history records at `data/history/`.
- Detects methodology or configuration changes and separates them into new comparability epochs so historical trends remain trustworthy. This tracking is suspended while `system.release_stage` is `alpha` (the current stage); it starts when the stage is set to `stable` at version 1.
- Refreshes on default-branch pushes, twice monthly, and on manual workflow dispatch with GitHub Actions, while preserving the last successful GitHub Pages deployment if a run fails.

The [audio benchmark archive](docs/audio-benchmarks/README.md) provides reusable speech-generation scores for research. It is not part of the published rankings.

## GitHub Pages setup
A repository administrator must enable Pages once: open [Settings → Pages](https://github.com/shaktisinghr/antimax/settings/pages) and select **GitHub Actions** under **Build and deployment → Source**. The workflow token cannot create the Pages site. If **Check GitHub Pages configuration** reports `Not Found`, check this setting before re-running the workflow.

After enabling Pages, run **Refresh leaderboard** from the Actions tab on the default branch, or push or merge a change to that branch. The scoreboard becomes available after the deploy job succeeds. A manual run on a feature branch builds and uploads the site artifact without publishing or pushing history. Pull requests run the offline `test` job (compile, config validation, unit tests) and then the `build` job (fetch, score, and render the site); they never upload Pages or history artifacts, deploy, or push history. History-only commits do not trigger another refresh.
## Configuration
Benchmarks, use cases, weights, score scales, source mappings, and model aliases are defined in [`config.yaml`](config.yaml). Disabled benchmark mappings must be reviewed and verified before they are enabled.
## Local development
Create a project-local virtual environment, install dependencies, and run the test suite:
```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest -q
```
Build the static site locally:
```bash
python -m src.main --out build/site --history-dir docs/data/history
```
