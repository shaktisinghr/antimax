# Anti-Maxing AI Leaderboard
A reproducible, static leaderboard for comparing AI models across anti-maxing benchmarks.
**Published scoreboard:** https://shaktisinghr.github.io/antimax/
## Features
- Ranks models by use case with normalized 0-100 benchmark scores.
- Uses fixed, documented benchmark weights and marks rows without enough weighted coverage as ineligible.
- Applies model aliases to merge known name variants without fuzzy matching.
- Supports Hugging Face leaderboard data, CodeSOTA registry data, Hugging Face per-model results datasets, commit-pinned GitHub CSV/JSON files, and allowlisted JSON/CSV exports.
- Ships three use cases: **Development & Coding** (CodeSOTA), **Hallucination Resistance** ([Vectara HHEM leaderboard](https://github.com/vectara/hallucination-leaderboard), factual consistency rate) and **Pushback on Nonsense** ([BullshitBench](https://github.com/petergpt/bullshit-benchmark), average judge score on a 0–2 scale).
- Renders a self-contained, responsive page with light/dark themes, use-case tabs, podium and bar charts, score distributions, searchable and sortable tables, and a history trend chart. It uses no external scripts, fonts, or CDNs and works without JavaScript.
- Keeps source revisions, verification status, result links, and benchmark metadata visible with each result.
- Publishes machine-readable snapshots at `data/latest.json` and date-stamped history records at `data/history/`.
- Detects methodology or configuration changes and separates them into new comparability epochs so historical trends remain trustworthy.
- Refreshes on default-branch pushes, twice monthly, and on manual workflow dispatch with GitHub Actions, while preserving the last successful GitHub Pages deployment if a run fails.
## GitHub Pages setup
A repository administrator must enable Pages once: open [Settings → Pages](https://github.com/shaktisinghr/antimax/settings/pages) and select **GitHub Actions** under **Build and deployment → Source**. The workflow token cannot create the Pages site. If **Check GitHub Pages configuration** reports `Not Found`, check this setting before re-running the workflow.

After enabling Pages, run **Refresh leaderboard** from the Actions tab on the default branch, or push or merge a change to that branch. The scoreboard becomes available after the deploy job succeeds. A manual run on a feature branch builds and uploads the site artifact without publishing or pushing history. History-only commits do not trigger another refresh.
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
