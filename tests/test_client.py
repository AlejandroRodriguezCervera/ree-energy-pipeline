from datetime import date

import httpx
import pytest
import respx

from ree_pipeline.client import REEAPIError, REEClient, date_chunks
from ree_pipeline.config import DATASETS


def test_date_chunks_cover_range_without_overlap():
    chunks = list(date_chunks(date(2024, 1, 1), date(2024, 3, 1), 28))
    assert chunks[0] == (date(2024, 1, 1), date(2024, 1, 28))
    assert chunks[-1][1] == date(2024, 3, 1)
    for (_, prev_end), (nxt_start, _) in zip(chunks, chunks[1:], strict=False):
        assert (nxt_start - prev_end).days == 1


def test_date_chunks_single_day():
    assert list(date_chunks(date(2024, 1, 1), date(2024, 1, 1), 7)) == [
        (date(2024, 1, 1), date(2024, 1, 1))
    ]


def test_date_chunks_rejects_inverted_range():
    with pytest.raises(ValueError):
        list(date_chunks(date(2024, 2, 1), date(2024, 1, 1), 7))


@respx.mock
def test_fetch_sends_expected_params(prices_payload):
    ds = DATASETS["market_prices"]
    route = respx.get(f"https://apidatos.ree.es{ds.path}").mock(
        return_value=httpx.Response(200, json=prices_payload)
    )
    with REEClient(min_interval_s=0) as client:
        payload = client.fetch(ds, date(2024, 3, 25), date(2024, 3, 26))
    assert payload["included"]
    params = route.calls.last.request.url.params
    assert params["start_date"] == "2024-03-25T00:00"
    assert params["end_date"] == "2024-03-26T23:59"
    assert params["time_trunc"] == "hour"


@respx.mock
def test_fetch_retries_on_server_error(prices_payload, monkeypatch):
    monkeypatch.setattr("time.sleep", lambda *_: None)
    ds = DATASETS["market_prices"]
    route = respx.get(f"https://apidatos.ree.es{ds.path}").mock(
        side_effect=[httpx.Response(503), httpx.Response(200, json=prices_payload)]
    )
    with REEClient(min_interval_s=0) as client:
        client.fetch.retry.sleep = lambda *_: None  # type: ignore[attr-defined]
        client.fetch(ds, date(2024, 3, 25), date(2024, 3, 25))
    assert route.call_count == 2


@respx.mock
def test_fetch_raises_on_api_error_document():
    ds = DATASETS["demand"]
    respx.get(f"https://apidatos.ree.es{ds.path}").mock(
        return_value=httpx.Response(200, json={"errors": [{"code": 500, "title": "x"}]})
    )
    with REEClient(min_interval_s=0) as client, pytest.raises(REEAPIError):
        client.fetch(ds, date(2024, 1, 1), date(2024, 1, 2))


@respx.mock
def test_fetch_does_not_retry_client_errors():
    ds = DATASETS["demand"]
    route = respx.get(f"https://apidatos.ree.es{ds.path}").mock(return_value=httpx.Response(400))
    with REEClient(min_interval_s=0) as client, pytest.raises(httpx.HTTPStatusError):
        client.fetch(ds, date(2024, 1, 1), date(2024, 1, 2))
    assert route.call_count == 1
