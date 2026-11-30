from __future__ import annotations

from datetime import timedelta

import pytest
import requests

from core.assertion import ApiAssert


def make_response(elapsed_ms: int) -> requests.Response:
    response = requests.Response()
    response.status_code = 200
    response.elapsed = timedelta(milliseconds=elapsed_ms)
    return response


@pytest.mark.unit
def test_response_time_passes_within_limit() -> None:
    ApiAssert.response_time(make_response(200), max_ms=3000)


@pytest.mark.unit
def test_response_time_fails_when_exceeded() -> None:
    with pytest.raises(AssertionError, match="响应耗时超出预期"):
        ApiAssert.response_time(make_response(500), max_ms=300)
