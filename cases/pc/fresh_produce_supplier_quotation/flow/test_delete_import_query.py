"""白名单 happy 流程：有数据 → 删 → 导 → 查。"""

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
@pytest.mark.flow
@pytest.mark.write_api
@pytest.mark.destructive_write_api
class TestWhitelistDeleteImportFlow:
    @allure.title(
        "生鲜厂商报价系统·白名单流程：有数据 → 删除 → 导入 → 查询 "
        "POST /portal/quote/whitelist/delete → importPreview → importConfirm"
    )
    def test_有数据_删除后导入再查询(
        self,
        quote_whitelist_interface: WhitelistInterface, # 接口对象
        module_db_client,
        whitelist_target: dict[str, str],
        whitelist_single_import_file,
        flow_record_id: int, # 调用fixture 测试数据
    ) -> None:
        area_id = whitelist_target["area_id"]
        item_no = whitelist_target["item_no"]
        db = module_db_client("fresh_produce_supplier_quotation")

        # 流程起点由 flow_record_id fixture 保证：没数据先造数，有数据直接复用
        # 1. 删除该记录（请求体是 id 数组）
        delete_response = quote_whitelist_interface.delete([flow_record_id])
        ApiAssert.status_code(delete_response, 200)
        assert_response_time_from_response(
            delete_response,
            ApiCategory.WRITE_UPDATE,
        )
        QuoteAssert.success(delete_response)

        # 2. 删除后接口闭环：查询查不到
        after_delete_response = quote_whitelist_interface.query_list(
            area_id=area_id,
            item_no=item_no,
        )
        ApiAssert.status_code(after_delete_response, 200)
        assert_response_time_from_response(
            after_delete_response,
            ApiCategory.READ_LIST,
        )
        after_delete_body = QuoteAssert.success(after_delete_response)
        assert after_delete_body["body"]["total"] == 0, (
            f"删除后仍能查到记录：areaId={area_id}，itemNo={item_no}"
        )
        assert after_delete_body["body"]["list"] == []

        # 3. DB 兜底 1：物理删除无记录，或软删后最新一条为 status=9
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

        # 4-5. 导入文件并预览（当前 importPreview 为上传 + 预览一体）
        preview_response = quote_whitelist_interface.import_preview(
            whitelist_single_import_file
        )
        ApiAssert.status_code(preview_response, 200)
        assert_response_time_from_response(
            preview_response,
            ApiCategory.WRITE_CREATE,
        )
        preview_items = QuoteAssert.import_preview(
            preview_response,
            expected_total=1,
        )
        preview_item = preview_items[0]
        assert str(preview_item["areaId"]) == area_id
        assert str(preview_item["itemNo"]) == item_no
        assert preview_item["verStatus"] == 1
        assert preview_item["verResult"] == "通过, 待导入"

        # 6. 正式导入
        confirm_response = quote_whitelist_interface.import_confirm(
            preview_items
        )
        ApiAssert.status_code(confirm_response, 200)
        assert_response_time_from_response(
            confirm_response,
            ApiCategory.WRITE_BATCH,
        )
        QuoteAssert.success(confirm_response)

        # 7. 导入后接口闭环：查询能查到，且主键与预览一致
        after_import_response = quote_whitelist_interface.query_list(
            area_id=area_id,
            item_no=item_no,
        )
        ApiAssert.status_code(after_import_response, 200)
        assert_response_time_from_response(
            after_import_response,
            ApiCategory.READ_LIST,
        )
        after_import_body = QuoteAssert.success(after_import_response)
        assert after_import_body["body"]["total"] >= 1
        imported = next(
            (
                item
                for item in after_import_body["body"]["list"]
                if str(item["itemNo"]) == item_no
            ),
            None,
        )
        assert imported is not None, (
            f"导入后查询不到目标记录：areaId={area_id}，itemNo={item_no}"
        )
        assert str(imported["areaId"]) == area_id
        assert imported["itemName"], "导入后商品名称为空"

        # 8. DB 兜底 2：最新一条存在，且名称/分类/条线与商品主数据一致
        imported_row = fetch_latest_whitelist_by_item(
            db,
            area_id=area_id,
            item_no=item_no,
        )
        assert imported_row is not None, (
            f"导入后数据库中未找到记录：areaId={area_id}，itemNo={item_no}"
        )
        assert imported_row["status"] == 1
        for field in (
            "item_name",
            "category_code",
            "category_name",
            "line_code",
            "line_name",
        ):
            assert imported_row[field] == imported_row[f"master_{field}"], (
                f"导入后 {field} 与商品主数据不一致："
                f"白名单 {imported_row[field]!r}，"
                f"主数据 {imported_row[f'master_{field}']!r}"
            )
