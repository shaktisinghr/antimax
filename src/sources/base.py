"""Shared source-adapter types, HTTP helper, and errors."""
from __future__ import annotations

import hashlib
import json
import os
import random
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable

MAX_ATTEMPTS = 5
CONNECT_TIMEOUT = 30
MAX_BYTES = 200 * 1024 * 1024


class SourceError(RuntimeError):
    """A fetch or schema failure. Fails the whole refresh."""


@dataclass(frozen=True)
class RawScore:
    source: str
    source_record_id: str
    source_revision: str
    fetched_at: str
    model_id: str
    benchmark_key: str
    source_dataset_id: str
    task_id: str | None
    metric: str
    raw_value: float
    raw_unit: str
    evaluation_date: str | None
    verification_status: str
    evaluation_protocol: str | None
    result_url: str | None


def http_get_bytes(
    url: str,
    headers: dict[str, str] | None = None,
    sleep: Callable[[float], None] = time.sleep,
    opener: Callable[..., Any] = urllib.request.urlopen,
    accept: str = "application/json",
) -> bytes:
    """GET a body with bounded retries on transient errors and HTTP 429."""
    if not url.startswith("https://"):
        raise SourceError(f"refusing non-https URL: {url}")
    req = urllib.request.Request(url, headers={"Accept": accept, **(headers or {})})
    for attempt in range(MAX_ATTEMPTS):
        retry_after = None
        try:
            with opener(req, timeout=CONNECT_TIMEOUT) as resp:
                body = resp.read(MAX_BYTES + 1)
            if len(body) > MAX_BYTES:
                raise SourceError(f"response too large: {url}")
            return body
        except urllib.error.HTTPError as e:
            if e.code != 429 and e.code < 500:
                raise SourceError(f"HTTP {e.code} from {url}") from e
            retry_after = e.headers.get("Retry-After") if e.headers else None
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            pass
        if attempt == MAX_ATTEMPTS - 1:
            raise SourceError(f"giving up on {url} after {MAX_ATTEMPTS} attempts")
        delay = min(2 ** attempt, 30) + random.random()
        if retry_after and retry_after.isdigit():
            delay = max(delay, min(int(retry_after), 120))
        sleep(delay)
    raise SourceError(f"unreachable: {url}")


def http_get_text(url: str, headers: dict[str, str] | None = None, **kwargs: Any) -> str:
    try:
        return http_get_bytes(url, headers, **kwargs).decode("utf-8")
    except UnicodeDecodeError as e:
        raise SourceError(f"response from {url} is not UTF-8") from e


def http_get_json(url: str, headers: dict[str, str] | None = None, **kwargs: Any) -> Any:
    text = http_get_text(url, headers, **kwargs)
    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        raise SourceError(f"invalid JSON from {url}") from e


class Cache:
    """On-disk cache to reduce repeated source load.

    Keys must include the immutable source revision and the benchmark/task identity, so a
    hit can never stand in for a different revision. Hits are recorded and published in the
    run metadata: cached data is never presented as a fresh observation.
    """

    def __init__(self, directory: str | os.PathLike[str]):
        self.dir = os.fspath(directory)
        self.hits: list[str] = []

    @staticmethod
    def key(*parts: str) -> str:
        return hashlib.sha256("\x00".join(parts).encode()).hexdigest()

    def get_or_fetch(self, parts: tuple[str, ...], fetch: Callable[[], Any]) -> Any:
        label = "|".join(parts)
        path = os.path.join(self.dir, self.key(*parts) + ".json")
        try:
            with open(path, encoding="utf-8") as f:
                entry = json.load(f)
            if entry.get("parts") == list(parts):
                self.hits.append(label)
                return entry["payload"]
        except (OSError, ValueError, AttributeError):
            pass  # missing or corrupt entry: refetch
        payload = fetch()
        os.makedirs(self.dir, exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"parts": list(parts), "payload": payload}, f)
        os.replace(tmp, path)
        return payload
