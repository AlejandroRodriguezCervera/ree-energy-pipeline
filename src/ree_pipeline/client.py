"""Thin, polite HTTP client for the REE REData API."""

from __future__ import annotations

import logging
import time
from collections.abc import Iterator
from datetime import date, timedelta
from typing import Any

import httpx
from tenacity import (
    retry,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)

from .config import API_BASE_URL, Dataset

log = logging.getLogger(__name__)

USER_AGENT = "ree-energy-pipeline/0.1 (open-source portfolio project)"


class REEAPIError(RuntimeError):
    """The API answered, but not with usable data."""


def _is_retryable(exc: BaseException) -> bool:
    if isinstance(exc, httpx.TransportError):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code in {429, 500, 502, 503, 504}
    return False


def date_chunks(start: date, end: date, chunk_days: int) -> Iterator[tuple[date, date]]:
    """Split the inclusive range [start, end] into windows of at most `chunk_days` days."""
    if end < start:
        raise ValueError(f"end ({end}) is before start ({start})")
    cursor = start
    while cursor <= end:
        window_end = min(cursor + timedelta(days=chunk_days - 1), end)
        yield cursor, window_end
        cursor = window_end + timedelta(days=1)


class REEClient:
    def __init__(
        self,
        base_url: str = API_BASE_URL,
        timeout: float = 30.0,
        min_interval_s: float = 0.5,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._http = httpx.Client(
            base_url=base_url,
            timeout=timeout,
            headers={"Accept": "application/json", "User-Agent": USER_AGENT},
            transport=transport,
        )
        self._min_interval_s = min_interval_s
        self._last_call = 0.0

    def __enter__(self) -> REEClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def close(self) -> None:
        self._http.close()

    def _throttle(self) -> None:
        wait = self._min_interval_s - (time.monotonic() - self._last_call)
        if wait > 0:
            time.sleep(wait)
        self._last_call = time.monotonic()

    @retry(
        retry=retry_if_exception(_is_retryable),
        wait=wait_exponential(multiplier=1, min=1, max=30),
        stop=stop_after_attempt(5),
        reraise=True,
    )
    def fetch(self, dataset: Dataset, start: date, end: date) -> dict[str, Any]:
        """Fetch one window (inclusive dates, Europe/Madrid local time) of a dataset."""
        self._throttle()
        params = {
            "start_date": f"{start.isoformat()}T00:00",
            "end_date": f"{end.isoformat()}T23:59",
            "time_trunc": dataset.time_trunc,
        }
        log.info("GET %s %s → %s", dataset.path, params["start_date"], params["end_date"])
        response = self._http.get(dataset.path, params=params)
        response.raise_for_status()
        payload = response.json()
        if "errors" in payload:
            raise REEAPIError(f"{dataset.name} {start}..{end}: {payload['errors']}")
        if not payload.get("included"):
            raise REEAPIError(f"{dataset.name} {start}..{end}: response has no series")
        return payload
