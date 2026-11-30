"""白名单导入预览接口 - 单接口用例。"""

from __future__ import annotations

import allure

from core.assertion import ApiAssert
from core.performance import ApiCategory, assert_response_time_from_response
from fixtures.quote_assertions import QuoteAssert
from interface.pc.fresh_produce_supplier_quotation.whitelist_interface import (
    WhitelistInterface,
)


@allure.feature("生鲜厂商报价系统")
class TestWhitelistImportPreview:
    @allure.title(
        "生鲜厂商报价系统·导入白名单预览 "
        "POST /portal/quote/whitelist/importPreview"
    )
    def test_导入白名单预览(
        self,
        quote_whitelist_interface: WhitelistInterface,
        area_mapping,
        whitelist_import_file,
    ) -> None:
        response = quote_whitelist_interface.import_preview(
            whitelist_import_file
        )
        ApiAssert.status_code(response, 200)
        # 导入预览按普通写操作标准：理想 1500ms，绝对上限 3000ms
        assert_response_time_from_response(response, ApiCategory.WRITE_CREATE)
        items = QuoteAssert.import_preview(response, expected_total=3)

        expected_item_nos = ["141285", "1923803", "12780"]
        assert [item["itemNo"] for item in items] == expected_item_nos

        for item in items:
            assert item["areaName"] == area_mapping[item["areaId"]]
            assert item["verStatus"] == 1
            assert item["verResult"] == "通过, 待导入"
