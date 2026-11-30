"""白名单删除接口 - 单接口用例。"""

from __future__ import annotations

import allure
import pytest

from core.assertion import ApiAssert
from core.performance import ApiCategory, assert_response_time_from_response
from fixtures.quote_assertions import QuoteAssert
from fixtures.quote_db_helpers import (
    WHITELIST_DELETED_STATUS,
    fetch_latest_whitelist_by_item,
)
from interface.pc.fresh_produce_supplier_quotation.whitelist_interface import (
    WhitelistInterface,
)


@allure.feature("生鲜厂商报价系统")
@pytest.mark.write_api
@pytest.mark.destructive_write_api
class TestWhitelistDelete:
    @allure.title(
        "生鲜厂商报价系统·删除白名单（单接口） "
        "POST /portal/quote/whitelist/delete"
    )
    def test_删除白名单_软删(
        self,
        quote_whitelist_interface: WhitelistInterface,
        module_db_client,
        whitelist_target: dict[str, str],
        whitelist_delete_case: int,
    ) -> None:
        area_id = whitelist_target["area_id"]
        item_no = whitelist_target["item_no"]
        db = module_db_client("fresh_produce_supplier_quotation")

        # 请求体是 id 数组；body=true 表示删除成功（2026-11-27 实测）
        delete_response = quote_whitelist_interface.delete(
            [whitelist_delete_case]
        )
        ApiAssert.status_code(delete_response, 200)
        assert_response_time_from_response(
            delete_response,
            ApiCategory.WRITE_UPDATE,
        )
        body = QuoteAssert.success(delete_response)
        assert body.get("body") is True, (
            f"删除响应 body 应为 true，实际：{body.get('body')!r}"
        )

        # 删除接口的直接落库结果：软删后 status=9；
        # 若后续改为物理删除，则查不到记录。
        deleted_row = fetch_latest_whitelist_by_item(
            db,
            area_id=area_id,
            item_no=item_no,
        )
        assert (
            deleted_row is None
            or deleted_row["status"] == WHITELIST_DELETED_STATUS
        ), (
            f"删除后记录状态异常：areaId={area_id}，itemNo={item_no}，"
            f"status={deleted_row['status'] if deleted_row else None}，"
            f"期望无记录或 status={WHITELIST_DELETED_STATUS}"
        )
