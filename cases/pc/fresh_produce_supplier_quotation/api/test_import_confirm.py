"""白名单导入确认接口 - 单接口用例。"""

from __future__ import annotations

from typing import Any

import allure
import pytest

from core.assertion import ApiAssert
from core.performance import ApiCategory, assert_response_time_from_response
from fixtures.quote_assertions import QuoteAssert
from fixtures.quote_db_helpers import (
    count_active_whitelist,
    fetch_item_master,
    fetch_whitelist_rows_by_items,
)
from interface.pc.fresh_produce_supplier_quotation.whitelist_interface import (
    WhitelistInterface,
)


@allure.feature("生鲜厂商报价系统")
@pytest.mark.write_api
@pytest.mark.destructive_write_api
class TestWhitelistImportConfirm:
    @allure.title(
        "生鲜厂商报价系统·导入白名单确认（单接口·显式入参） "
        "POST /portal/quote/whitelist/importConfirm"
    )
    def test_导入白名单确认_显式入参(
        self,
        quote_whitelist_interface: WhitelistInterface,
        module_db_client,
        import_confirm_payload: list[dict[str, Any]],
        import_confirm_existing_ids: set[int],
    ) -> None:
        db = module_db_client("fresh_produce_supplier_quotation")

        # 新增用例默认做全表启用数前后比对
        active_before = count_active_whitelist(db)

        confirm_response = quote_whitelist_interface.import_confirm(
            import_confirm_payload
        )
        ApiAssert.status_code(confirm_response, 200)
        assert_response_time_from_response(
            confirm_response,
            ApiCategory.WRITE_BATCH,
        )
        QuoteAssert.success(confirm_response)

        active_after = count_active_whitelist(db)
        assert active_after == active_before + len(import_confirm_payload), (
            f"导入确认后启用记录数应增加 {len(import_confirm_payload)}："
            f"执行前 {active_before}，执行后 {active_after}"
        )

        after_rows = fetch_whitelist_rows_by_items(db, import_confirm_payload)
        new_rows = [
            row
            for row in after_rows
            if row["id"] not in import_confirm_existing_ids
        ]

        for item in import_confirm_payload:
            created = [
                row
                for row in new_rows
                if str(row["area_id"]) == str(item["areaId"])
                and str(row["item_no"]) == str(item["itemNo"])
            ]
            assert len(created) == 1, (
                f"导入确认应为每个货号新增且仅新增 1 行："
                f"areaId={item['areaId']}，itemNo={item['itemNo']}，"
                f"实际 {len(created)} 行"
            )
            row = created[0]
            assert row["status"] == 1, (
                f"导入确认后状态异常：itemNo={item['itemNo']}"
            )

            # 白名单的名称/分类/条线由后端从商品主数据带出，逐字段比对
            master = fetch_item_master(
                db,
                area_id=str(item["areaId"]),
                item_no=str(item["itemNo"]),
            )
            for field in (
                "item_name",
                "category_code",
                "category_name",
                "line_code",
                "line_name",
            ):
                assert row[field] == master[field], (
                    f"导入确认后 {field} 与商品主数据不一致："
                    f"itemNo={item['itemNo']}，"
                    f"白名单 {row[field]!r}，主数据 {master[field]!r}"
                )
