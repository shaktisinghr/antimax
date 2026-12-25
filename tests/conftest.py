import pytest


@pytest.fixture(autouse=True)
def _isolate_github_env(monkeypatch):
    # Failure-path tests call src.main; without this they append to the CI job summary/outputs.
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    monkeypatch.delenv("GITHUB_OUTPUT", raising=False)
