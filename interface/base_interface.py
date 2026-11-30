from __future__ import annotations

from typing import Any

import requests

from core.assertion import ApiAssert
from core.config_loader import Config
from core.request_client import RequestClient


class BaseInterface:
    """业务接口对象基类，统一处理请求头和请求上下文。"""

    headers: dict[str, str] = {}

    def __init__(self, client: RequestClient, config: Config) -> None:
        self.client = client
        self.config = config
        self.headers = dict(config.get_env("headers", {}) or {})

    def request_api(
        self,
        method: str,
        path: str,
        *,
        payload: Any = None,
        params: Any = None,
        headers: dict[str, str] | None = None,
        raw_body: str | bytes | None = None,
        files: dict[str, Any] | None = None,
    ) -> requests.Response:
        """发起请求；路径由具体 Interface 类自己维护，不再从配置读取。"""
        merged_headers = dict(self.headers)
        if headers:
            merged_headers.update(headers)

        previous_context = self.client.context.copy()
        self.client.context = {
            **previous_context,
            "interface": self.__class__.__name__,
            "path": path,
            "method": method.upper(),
        }
        try:
            response = self.client.request(
                method,
                path,
                payload=payload,
                params=params,
                headers=merged_headers,
                raw_body=raw_body,
                files=files,
            )
            ApiAssert.skip_if_login_expired(response)
            return response
        finally:
            self.client.context = previous_context
