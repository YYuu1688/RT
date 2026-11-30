from __future__ import annotations

import json
from collections.abc import Iterable
from typing import Any
from urllib.parse import unquote

import requests
from loguru import logger

from core.auth.base import AuthProvider
from core.exceptions import AuthenticationError
from core.utils import extract_json_path


class BearerLoginAuth(AuthProvider):
    """调用账号密码登录接口获取 accessToken，供上层注入 Authorization: Bearer。"""

    DEFAULT_TOKEN_KEYS = (
        "accessToken",
        "access_token",
        "token",
        "session_token",
        "id_token",
    )

    def __init__(
        self,
        session: requests.Session,
        *,
        login_url: str,
        username: str = "",
        password: str = "",
        payload: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        params: dict[str, Any] | None = None,
        method: str = "POST",
        content_type: str = "json",
        token_keys: Iterable[str] | None = None,
        token_paths: Iterable[str] | None = None,
        cookie_name: str = "authorized-token",
        timeout: float = 15.0,
        verify_ssl: bool = True,
        code_field: str = "code",
        success_codes: Iterable[Any] = (200,),
        require_token: bool = True,
    ) -> None:
        self.session = session
        self.login_url = login_url
        self.username = username
        self.password = password
        self.payload = dict(payload or {})
        self.headers = dict(headers or {})
        self.params = dict(params or {})
        self.require_token = require_token
        self.method = method.upper()
        self.content_type = content_type.lower()
        self.token_keys = tuple(token_keys or self.DEFAULT_TOKEN_KEYS)
        self.token_paths = tuple(token_paths or ())
        self.cookie_name = cookie_name
        self.timeout = timeout
        self.verify_ssl = verify_ssl
        self.code_field = code_field
        self.success_codes = tuple(success_codes)

    def login(self) -> str:
        login_payload = self.payload or {"username": self.username, "password": self.password}
        request_headers = dict(self.headers)
        request_kwargs: dict[str, Any] = {
            "timeout": self.timeout,
            "verify": self.verify_ssl,
        }
        if self.content_type == "form":
            request_kwargs["data"] = login_payload
        else:
            request_kwargs["json"] = login_payload
            request_headers.setdefault("Content-Type", "application/json")
        if request_headers:
            request_kwargs["headers"] = request_headers
        if self.params:
            request_kwargs["params"] = self.params

        account = (
            login_payload.get("userId")
            or login_payload.get("username")
            or (login_payload.get("data") or {}).get("account")
            or self.username
        )
        logger.info("登录请求：{} {}，账号：{}", self.method, self.login_url, account)
        response = self.session.request(self.method, self.login_url, **request_kwargs)

        if response.status_code >= 400:
            raise AuthenticationError(
                f"登录 HTTP 异常：{response.status_code}，响应：{response.text}"
            )

        self._assert_business_success(response)
        token = self._extract_token(response)
        if not token:
            if self.require_token:
                raise AuthenticationError(f"登录响应中未找到 accessToken：{response.text}")
            logger.warning("登录响应中未找到 token，返回空：{}", response.text)
            return ""

        logger.info("登录成功：{}，token 长度：{}", account, len(token))
        return token

    def _assert_business_success(self, response: requests.Response) -> None:
        payload = self._safe_json(response)
        if not isinstance(payload, dict):
            return

        code = payload.get(self.code_field)
        if code is None:
            return

        expected = {str(item) for item in self.success_codes}
        if str(code) not in expected:
            message = payload.get("msg") or payload.get("message") or response.text
            raise AuthenticationError(
                f"登录业务码异常：{self.code_field}={code}，期望：{sorted(expected)}，响应：{message}"
            )

    def _extract_token(self, response: requests.Response) -> str:
        candidates: list[str] = []

        payload = self._safe_json(response)
        if isinstance(payload, dict):
            # 显式路径优先，适配 data.s 这类非标准 token 字段
            for path in self.token_paths:
                value = extract_json_path(payload, path)
                if isinstance(value, str) and value.strip():
                    candidates.append(value.strip())

            candidates.extend(self._values_by_keys(payload, self.token_keys))
            candidates.extend(self._values_by_keys(payload, self.DEFAULT_TOKEN_KEYS))
            data = payload.get("data")
            if isinstance(data, str) and data.strip():
                candidates.append(data.strip())

        for header_name in ("Authorization", "authorization", "x-token", "X-Token"):
            header_value = response.headers.get(header_name)
            if header_value:
                candidates.append(header_value)

        cookie_value = self.session.cookies.get(self.cookie_name)
        if cookie_value:
            candidates.extend(self._tokens_from_cookie(cookie_value))

        for raw_value in candidates:
            token = raw_value.strip()
            if token.lower().startswith("bearer "):
                token = token[7:].strip()
            if token:
                return token
        return ""

    @classmethod
    def _values_by_keys(cls, node: Any, keys: Iterable[str]) -> list[str]:
        target_keys = {str(key).lower() for key in keys}
        values: list[str] = []

        if isinstance(node, dict):
            for key, value in node.items():
                if key.lower() in target_keys and isinstance(value, str) and value.strip():
                    values.append(value)
                values.extend(cls._values_by_keys(value, target_keys))
        elif isinstance(node, list):
            for item in node:
                values.extend(cls._values_by_keys(item, target_keys))
        return values

    @classmethod
    def _tokens_from_cookie(cls, raw_value: str) -> list[str]:
        tokens: list[str] = []
        for candidate in (raw_value, unquote(raw_value)):
            try:
                data = json.loads(candidate)
            except (TypeError, ValueError):
                continue
            tokens.extend(cls._values_by_keys(data, cls.DEFAULT_TOKEN_KEYS))
        return tokens

    @staticmethod
    def _safe_json(response: requests.Response) -> Any:
        try:
            return response.json()
        except ValueError:
            return None
