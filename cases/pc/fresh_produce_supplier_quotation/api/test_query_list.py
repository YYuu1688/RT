"""白名单查询接口 - 单接口用例。"""

from __future__ import annotations

import allure
import pytest

from core.assertion import ApiAssert
from core.performance import ApiCategory, assert_response_time_from_response
from fixtures.quote_assertions import QuoteAssert
from fixtures.quote_db_helpers import (
    assert_whitelist_matches,
    count_whitelist,
    fetch_whitelist_page,
)
from interface.pc.fresh_produce_supplier_quotation.whitelist_interface import (
    WhitelistInterface,
)


@allure.feature("生鲜厂商报价系统")
@pytest.mark.smoke
class TestWhitelistQueryList:
    @allure.title(
        "生鲜厂商报价系统·查询白名单列表 "
        "POST /portal/quote/whitelist/queryList"
    )
    def test_查询白名单列表(
        self,
        quote_whitelist_interface: WhitelistInterface,
        module_db_client,
    ) -> None:
        # 查询华东区域第 1 页白名单
        response = quote_whitelist_interface.query_list(
            area_id="1",
            page_no=1,
            page_size=100,
        )

        # 接口契约：HTTP、响应耗时、rsCode/msg、分页、列表结构
        ApiAssert.status_code(response, 200)
        assert_response_time_from_response(response, ApiCategory.READ_LIST)
        body = QuoteAssert.success(response)
        QuoteAssert.pagination(response, page_no=1, page_size=100)
        QuoteAssert.whitelist_items(response, require_non_empty=True)

        # 列表只做总数级数据库比对，逐条字段比对放在精准搜索用例
        db = module_db_client("fresh_produce_supplier_quotation")
        db_total = count_whitelist(db, area_id="1")
        assert body["body"]["total"] == db_total, (
            f"白名单总数不一致：接口 {body['body']['total']}，数据库 {db_total}"
        )

    @allure.title(
        "生鲜厂商报价系统·按商品编码查询白名单与数据库一致性_精准搜索 "
        "POST /portal/quote/whitelist/queryList"
    )
    def test_按商品编码查询白名单_数据库一致性(
        self,
        quote_whitelist_interface: WhitelistInterface,
        module_db_client,
    ) -> None:
        item_no = "4143235"

        response = quote_whitelist_interface.query_list(
            area_id="1",
            item_no=item_no,
            page_no=1,
            page_size=100,
        )

        ApiAssert.status_code(response, 200)
        assert_response_time_from_response(response, ApiCategory.READ_LIST)
        body = QuoteAssert.success(response)
        api_items = QuoteAssert.whitelist_items(response, require_non_empty=True)

        # 响应与报价系统数据库逐条比对
        db = module_db_client("fresh_produce_supplier_quotation")

        db_total = count_whitelist(db, area_id="1", item_no=item_no)
        assert body["body"]["total"] == db_total, (
            f"白名单总数不一致：接口 {body['body']['total']}，数据库 {db_total}"
        )

        db_rows = fetch_whitelist_page(
            db,
            area_id="1",
            item_no=item_no,
            page_no=1,
            page_size=100,
        )
        assert_whitelist_matches(api_items, db_rows)
