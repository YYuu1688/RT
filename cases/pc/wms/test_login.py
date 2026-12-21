from __future__ import annotations

import allure
import pytest

from core.assertion import ApiAssert
from core.performance import ApiCategory, assert_response_time_from_response
from fixtures.pc_assertions import PcAssert
from interface.pc.wms.auth_interface import WmsAuthInterface


@allure.feature("WMS")
@pytest.mark.smoke
class TestWmsLogin:
    @allure.title("WMS·PC登录 POST /api/v1/sso/login/web")
    def test_WMS登录(self, wms_login_client, project_config) -> None:
        interface = WmsAuthInterface(wms_login_client, project_config)
        payload = project_config.get_env("wms.login.payload", {}) or {}

        response = interface.submit_login(payload=payload)

        ApiAssert.status_code(response, 200)
        assert_response_time_from_response(response, ApiCategory.WRITE_CORE)
        ApiAssert.business_code(response)
        ApiAssert.business_msg(response)

        token = PcAssert.login_token(response)
        assert token, "WMS 登录未返回 accessToken"

        data = response.json().get("data") or {}
        assert data.get("refreshToken"), "WMS 登录未返回 refreshToken"
        user_info = data.get("userInfo") or {}
        assert str(user_info.get("username")) == str(payload.get("username"))
