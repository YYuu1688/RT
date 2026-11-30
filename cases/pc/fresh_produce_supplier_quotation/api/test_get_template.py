"""白名单模板下载接口 - 单接口用例。"""

from __future__ import annotations

from pathlib import Path

import allure

from core.assertion import ApiAssert
from core.performance import ApiCategory, assert_response_time_from_response
from core.request_client import RequestClient
from fixtures.file_assertions import FileAssert
from fixtures.quote_assertions import QuoteAssert
from interface.pc.fresh_produce_supplier_quotation.whitelist_interface import (
    WhitelistInterface,
)


@allure.feature("生鲜厂商报价系统")
class TestWhitelistGetTemplate:
    @allure.title(
        "生鲜厂商报价系统·下载白名单模板 "
        "GET /portal/quote/whitelist/getTemplate"
    )
    def test_下载白名单模板(
        self,
        quote_whitelist_interface: WhitelistInterface,
        quote_file_client: RequestClient,
    ) -> None:
        # 第一步：获取模板文件地址
        template_response = quote_whitelist_interface.get_template()
        ApiAssert.status_code(template_response, 200)
        assert_response_time_from_response(
            template_response,
            ApiCategory.READ_DETAIL,
        )
        template_url = QuoteAssert.template_url(template_response)

        # 第二步：用无鉴权客户端下载文件，保存到 logs/downloads
        file_response = quote_file_client.get(template_url)
        assert_response_time_from_response(
            file_response,
            ApiCategory.READ_DETAIL,
        )
        FileAssert.xlsx(
            file_response,
            sheet_name="Sheet1",
            expected_headers=("区域", "货号"),
            save_to=Path("logs/downloads/whitelist_template.xlsx"),
        )
