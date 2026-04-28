from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


DEFAULT_HEADERS = {
    "User-Agent": "tactile-braille-display-corpus-pipeline/1.0",
    "Accept": "*/*",
}


@dataclass
class HttpClient:
    timeout_seconds: int
    pause_seconds: float
    max_attempts: int = 3
    backoff_base_seconds: float = 1.0

    def _sleep_for_backoff(self, attempt: int) -> None:
        delay = self.backoff_base_seconds * (2 ** (attempt - 1))
        time.sleep(delay)

    def _request_bytes(self, url: str) -> bytes:
        last_error: Exception | None = None
        for attempt in range(1, self.max_attempts + 1):
            request = Request(url, headers=DEFAULT_HEADERS)
            try:
                with urlopen(request, timeout=self.timeout_seconds) as response:
                    payload = response.read()
                time.sleep(self.pause_seconds)
                return payload
            except (TimeoutError, URLError, HTTPError) as exc:
                last_error = exc
                if attempt >= self.max_attempts:
                    raise
                self._sleep_for_backoff(attempt)
        if last_error is not None:
            raise last_error
        raise RuntimeError(f"Request failed without an exception for {url}")

    def fetch_text(self, url: str) -> str:
        payload = self._request_bytes(url)
        return payload.decode("utf-8", errors="replace")

    def fetch_json(self, url: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        query = urlencode(params or {}, doseq=True)
        full_url = f"{url}?{query}" if query else url
        last_error: json.JSONDecodeError | None = None
        for attempt in range(1, self.max_attempts + 1):
            try:
                return json.loads(self.fetch_text(full_url))
            except json.JSONDecodeError as exc:
                last_error = exc
                if attempt >= self.max_attempts:
                    raise
                self._sleep_for_backoff(attempt)
        if last_error is not None:
            raise last_error
        raise RuntimeError(f"JSON fetch failed without an exception for {full_url}")

    def download_file(self, url: str, destination: Path) -> None:
        destination.write_bytes(self._request_bytes(url))
