from __future__ import annotations

import requests

from interface.base_interface import BaseInterface


class WmsAuthInterface(BaseInterface):
    """WMS 项目 PC 登录接口。"""

    LOGIN_API = "/api/v1/sso/login/web"
    SWITCH_API = "/api/v1/sso/switch"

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

    def switch_dc(
        self,
        dc_code: str,
        token: str,
        headers: dict[str, str] | None = None,
    ) -> requests.Response:
        """切换当前配送中心工作区，返回新的 accessToken。

        账号默认登录到 last_dc_code 对应的配送中心；测试需要固定在指定
        配送中心操作时，登录后调用该接口切换。
        """
        switch_headers = {"Authorization": f"Bearer {token}"}
        if headers:
            switch_headers.update(headers)
        return self.request_api(
            "POST",
            self.SWITCH_API,
            payload={"terminal": "dc", "dcCode": str(dc_code)},
            headers=switch_headers,
        )
