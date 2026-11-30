from __future__ import annotations

import allure
import pytest

from core.assertion import ApiAssert
from core.performance import ApiCategory, assert_response_time_from_response
from fixtures.pc_assertions import PcAssert
from interface.pc.auth_interface import AuthInterface


@allure.feature("PC")
@pytest.mark.smoke
class TestPcLogin:
    @allure.title("PC·SSO 登录 POST /openapi/ssoLogin")
    def test_PC登录(self, pc_login_client, project_config) -> None:
        interface = AuthInterface(pc_login_client, project_config)
        payload = project_config.get_env("pc.login.payload", {}) or {}

        response = interface.submit_login(payload=payload)

        # 协议层：HTTP 必须为 200
        ApiAssert.status_code(response, 200)
        assert_response_time_from_response(response, ApiCategory.WRITE_CORE)
        # 业务层：PC 使用 code=200
        ApiAssert.business_code(response)
        # 登录响应必须能拿到 token
        token = PcAssert.login_token(response)
        assert token, "PC 登录未返回 token"
