from __future__ import annotations

import json
from datetime import timedelta
from typing import Any

import pytest
import requests

from core.request_client import RequestClient


class FakeSession:
    def __init__(self, response: requests.Response) -> None:
        self.response = response
        self.calls: list[dict[str, Any]] = []

    def request(self, method: str, url: str, **kwargs: Any) -> requests.Response:
        self.calls.append({"method": method, "url": url, "kwargs": kwargs})
        return self.response


def json_response(payload: dict[str, Any]) -> requests.Response:
    response = requests.Response()
    response.status_code = 200
    response._content = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    response.headers.update({"Content-Type": "application/json"})
    response.elapsed = timedelta(milliseconds=1)
    return response


@pytest.mark.unit
def test_request_client_merges_default_headers_and_redacts_token_fields() -> None:
    session = FakeSession(
        json_response(
            {
                "code": 200,
                "token": "body-token",
                "data": {"x-token": "nested-token", "session_token": "session-token", "name": "保留字段"},
            }
        )
    )
    client = RequestClient(
        base_url="https://srm-api.test",
        session=session,
        default_headers={"x-token": "default-token"},
    )

    response = client.get("/demo", headers={"x-trace-id": "trace-1"})

    assert response.status_code == 200
    assert session.calls[0]["kwargs"]["headers"] == {
        "x-token": "default-token",
        "x-trace-id": "trace-1",
    }
    assert client.trace_log[0]["请求头"]["x-token"] == "***"
    assert client.trace_log[0]["响应体"]["token"] == "***"
    assert client.trace_log[0]["响应体"]["data"]["x-token"] == "***"
    assert client.trace_log[0]["响应体"]["data"]["session_token"] == "***"
    assert client.trace_log[0]["响应体"]["data"]["name"] == "保留字段"


@pytest.mark.unit
def test_request_client_redacts_form_encoded_password_body() -> None:
    session = FakeSession(json_response({"code": 200}))
    client = RequestClient(base_url="https://sso.test", session=session)

    client.post(
        "/login",
        raw_body="username=demo&password=secret123&execution=abc",
    )

    assert client.trace_log[0]["请求体"] == {
        "username": "demo",
        "password": "***",
        "execution": "abc",
    }
    assert "secret123" not in json.dumps(
        client.trace_log[0],
        ensure_ascii=False,
    )
