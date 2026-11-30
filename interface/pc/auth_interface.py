from __future__ import annotations

import requests

from interface.base_interface import BaseInterface


class AuthInterface(BaseInterface):
    """PC 登录接口。路径常量归属 Interface 层，供 conftest 复用。"""

    SSO_LOGIN_API = "/openapi/ssoLogin"

    def submit_login(
        self,
        payload: dict | None = None,
        headers: dict[str, str] | None = None,
        params: dict | None = None,
    ) -> requests.Response:
        return self.request_api(
            "POST",
            self.SSO_LOGIN_API,
            payload=payload,
            headers=headers,
            params=params,
        )
