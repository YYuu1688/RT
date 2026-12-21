from __future__ import annotations

import requests

from interface.base_interface import BaseInterface


class WmsAuthInterface(BaseInterface):
    """WMS 项目 PC 登录接口。"""

    LOGIN_API = "/api/v1/sso/login/web"

    def submit_login(
        self,
        payload: dict | None = None,
        headers: dict[str, str] | None = None,
    ) -> requests.Response:
        """提交账号密码（MD5）登录，返回 accessToken/refreshToken。"""
        return self.request_api(
            "POST",
            self.LOGIN_API,
            payload=payload,
            headers=headers,
        )
