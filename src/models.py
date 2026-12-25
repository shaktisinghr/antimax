"""Deterministic model-ID normalization used to match one model across sources.

Sources spell the same model differently, e.g. ``Claude Opus 4.5`` (CodeSOTA),
``anthropic/claude-opus-4-5-20251101`` (Vectara) and ``anthropic/claude-opus-4.5@reasoning=high``
(BullshitBench). ``model_key`` maps all three to ``claude-opus-4.5``. The rules only remove
packaging (provider prefix, snapshot date, reasoning-effort/serving suffixes, case and separators);
they never guess between different model names. Anything they cannot unify is handled by the
reviewed aliases in config.yaml, which are applied to both the reported and the normalized ID.
"""
from __future__ import annotations

import re

_VARIANT_SUFFIX = re.compile(r"@reasoning=[^/]*$")
_SERVING_SUFFIX = re.compile(r":(free|thinking|beta|exacto|nitro|floor|\d+)$")
_PARENS = re.compile(r"\s*\([^)]*\)")
_DATE = re.compile(r"-(\d{8}|\d{4}-\d{2}-\d{2}|20\d{2}-\d{2})$")
# Trailing tokens that select a reasoning effort, serving mode or quantization of the same model.
# "max" and "pro" are deliberately absent: they are part of real model names (qwen3.8-max).
_EFFORT = re.compile(r"-(minimal|low|medium|high|xhigh|thinking|reasoning|non-reasoning|fp8|instruct|webdev)$")
_DOTTED = re.compile(r"(?<=\d)-(?=\d+(?:-|$))")
_P_DECIMAL = re.compile(r"(?<=\d)p(?=\d)")
_ROLLING_ALIAS = re.compile(r"(?:^|-)latest$")


def model_key(model_id: str) -> str:
    s = _VARIANT_SUFFIX.sub("", model_id.strip())
    s = _SERVING_SUFFIX.sub("", s)
    s = _PARENS.sub("", s)
    s = s.rsplit("/", 1)[-1].lower()
    s = re.sub(r"[\s_]+", "-", s)
    s = re.sub(r"-{2,}", "-", s).strip("-")
    s = _DATE.sub("", s)
    while True:
        stripped = _EFFORT.sub("", s)
        if stripped == s:
            break
        s = stripped
    s = _P_DECIMAL.sub(".", s)
    # "claude-opus-4-5" -> "claude-opus-4.5"; "gemma-3-27b" is untouched (27b is not a version).
    while True:
        dotted = _DOTTED.sub(".", s, count=1)
        if dotted == s:
            break
        s = dotted
    return s or model_id


def is_rolling_alias(model_id: str) -> bool:
    """True for unversioned rolling aliases (e.g. ``chatgpt-image-latest``) whose weights drift silently."""
    return bool(_ROLLING_ALIAS.search(model_key(model_id)))
