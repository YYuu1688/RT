"""PC 响应断言封装。"""

from __future__ import annotations

import pytest
import requests

from core.utils import extract_json_path


class PcAssert:
    """PC 通用响应断言。"""

    @staticmethod
    def login_token(response: requests.Response) -> str:
        """从登录响应中提取 token，兼容常见字段位置。"""
        body = response.json()
        for path in (
            "data.s",
            "data.accessToken",
            "data.access_token",
            "data.token",
            "accessToken",
            "access_token",
            "token",
        ):
            value = extract_json_path(body, path)
            if value:
                return str(value)

        pytest.fail(f"PC 登录响应中未找到 token：{response.text}", pytrace=False)
