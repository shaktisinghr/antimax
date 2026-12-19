## Live Runs & Publishing

- **Never attempt live network/GitHub API runs or Pages deployments inside the Copilot agent sandbox.** Outbound GitHub API and external network calls are restricted by design.
- Verify changes strictly via offline unit/fixture tests (`/opt/copilot-venv/bin/pytest`).
- Live runs and leaderboard publishing are executed exclusively via GitHub Actions (`workflow_dispatch` or scheduled cron).
