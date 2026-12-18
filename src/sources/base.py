"""Shared source-adapter types, HTTP helper, and errors."""
from __future__ import annotations

import json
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


def http_get_json(
    url: str,
    headers: dict[str, str] | None = None,
    sleep: Callable[[float], None] = time.sleep,
    opener: Callable[..., Any] = urllib.request.urlopen,
) -> Any:
    """GET JSON with bounded retries on transient errors and HTTP 429."""
    if not url.startswith("https://"):
        raise SourceError(f"refusing non-https URL: {url}")
    req = urllib.request.Request(url, headers={"Accept": "application/json", **(headers or {})})
    for attempt in range(MAX_ATTEMPTS):
        retry_after = None
        try:
            with opener(req, timeout=CONNECT_TIMEOUT) as resp:
                body = resp.read(MAX_BYTES + 1)
            if len(body) > MAX_BYTES:
                raise SourceError(f"response too large: {url}")
            return json.loads(body)
        except urllib.error.HTTPError as e:
            if e.code != 429 and e.code < 500:
                raise SourceError(f"HTTP {e.code} from {url}") from e
            retry_after = e.headers.get("Retry-After") if e.headers else None
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            last = e
        except json.JSONDecodeError as e:
            raise SourceError(f"invalid JSON from {url}") from e
        if attempt == MAX_ATTEMPTS - 1:
            raise SourceError(f"giving up on {url} after {MAX_ATTEMPTS} attempts")
        delay = min(2 ** attempt, 30) + random.random()
        if retry_after and retry_after.isdigit():
            delay = max(delay, min(int(retry_after), 120))
        sleep(delay)
    raise SourceError(f"unreachable: {url}")
