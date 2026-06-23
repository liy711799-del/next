"""R-P1-006: transient LLM failures (429/5xx/timeout/connection) should retry with backoff,
while deterministic errors propagate immediately."""
from __future__ import annotations

import asyncio

import httpx
import pytest
from openai import APITimeoutError

from app.llm.client import _with_retry, _with_retry_async
from app.settings import settings


def _timeout() -> APITimeoutError:
    return APITimeoutError(request=httpx.Request("POST", "http://x"))


@pytest.fixture(autouse=True)
def _fast_retries():
    old_delay, old_max = settings.llm_retry_base_delay_s, settings.llm_max_retries
    settings.llm_retry_base_delay_s = 0.0
    settings.llm_max_retries = 2
    try:
        yield
    finally:
        settings.llm_retry_base_delay_s, settings.llm_max_retries = old_delay, old_max


def test_retry_transient_then_succeeds():
    calls = {"n": 0}

    def fn():
        calls["n"] += 1
        if calls["n"] < 3:
            raise _timeout()
        return "ok"

    assert _with_retry(fn) == "ok"
    assert calls["n"] == 3  # 2 retries + success


def test_retry_exhausts_and_raises():
    calls = {"n": 0}

    def fn():
        calls["n"] += 1
        raise _timeout()

    with pytest.raises(APITimeoutError):
        _with_retry(fn)
    assert calls["n"] == 3  # 1 + max_retries(2)


def test_non_retryable_propagates_immediately():
    calls = {"n": 0}

    def fn():
        calls["n"] += 1
        raise ValueError("bad request")

    with pytest.raises(ValueError):
        _with_retry(fn)
    assert calls["n"] == 1  # no retry on deterministic errors


def test_async_retry_transient_then_succeeds():
    calls = {"n": 0}

    async def fn():
        calls["n"] += 1
        if calls["n"] < 2:
            raise _timeout()
        return "ok"

    assert asyncio.run(_with_retry_async(fn)) == "ok"
    assert calls["n"] == 2
