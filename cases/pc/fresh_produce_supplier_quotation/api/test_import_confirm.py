"""白名单导入确认接口 - 单接口用例。"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import allure
import pytest

from core.assertion import ApiAssert
from core.performance import ApiCategory, assert_response_time_from_response
from fixtures.quote_assertions import QuoteAssert
from fixtures.quote_db_helpers import (
    count_active_whitelist,
    count_active_whitelist_by_area,
    fetch_item_master,
    fetch_whitelist_by_item,
)
from interface.pc.fresh_produce_supplier_quotation.whitelist_interface import (
    WhitelistInterface,
)

IMPORT_CONFIRM_PATH = "/portal/quote/whitelist/importConfirm"

# importConfirm 的业务错误码（2026-12-04 实测）：
# 空数组、null 元素返回这个码
IMPORT_NOT_FOUND_CODE = "rtmart-quote-portal-030301"

# 正常导入数据集：区域 + 货号；华中暂无数据，先不覆盖
IMPORT_CONFIRM_CASES = [
    ("1", "4267689"),
    ("2", "203149"),
    ("3", "844771"),
    ("5", "1001141"),
]

# 结构校验：不传/空/异常 body
STRUCTURE_CASES = [
    ("no_body", "__NO_BODY__", 400, None),
    ("null_body", "__NULL_BODY__", 400, None),
    ("empty_array", [], 200, IMPORT_NOT_FOUND_CODE),
    ("null_element", [None], 200, IMPORT_NOT_FOUND_CODE),
]

def _item(**overrides) -> dict:
    item = {
        "lineNo": 2,
        "areaId": "1",
        "areaName": "华东",
        "itemNo": "4267689",
        "verStatus": 1,
        "verResult": "通过, 待导入",
    }
    item.update(overrides)
    return item


def _without(field: str) -> dict:
    item = _item()
    item.pop(field)
    return item


def _import(interface, payload=None, raw_body=None):
    return interface.request_api(
        "POST",
        IMPORT_CONFIRM_PATH,
        payload=payload,
        raw_body=raw_body,
    )


@allure.feature("生鲜厂商报价系统")
@pytest.mark.smoke
@pytest.mark.write_api
@pytest.mark.destructive_write_api
class TestWhitelistImportConfirm:
    @allure.title(
        "生鲜厂商报价系统·导入白名单确认（正常导入） "
        "POST /portal/quote/whitelist/importConfirm"
    )
    @pytest.mark.parametrize(
        "import_confirm_case_target",
        IMPORT_CONFIRM_CASES,
        indirect=True,
    )
    def test_导入白名单确认_正常导入(
        self,
        quote_whitelist_interface: WhitelistInterface,
        module_db_client,
        area_mapping,
        import_confirm_case_target: dict,
    ) -> None:
        area_id = import_confirm_case_target["area_id"]
        item_no = import_confirm_case_target["item_no"]
        db = module_db_client("fresh_produce_supplier_quotation")

        # 1. 起点：fixture 已快照并清空目标记录，这里再确认一次
        assert len(
            fetch_whitelist_by_item(
                db,
                area_id=area_id,
                item_no=item_no,
            )
        ) == 0
        global_before = count_active_whitelist(db)
        area_before = count_active_whitelist_by_area(db, area_id=area_id)

        # 2. 单条导入
        payload = [
            {
                "lineNo": 2,
                "areaId": area_id,
                "areaName": area_mapping[area_id],
                "itemNo": item_no,
                "verStatus": 1,
                "verResult": "通过, 待导入",
            }
        ]
        response = quote_whitelist_interface.import_confirm(payload)
        ApiAssert.status_code(response, 200)
        assert_response_time_from_response(
            response,
            ApiCategory.WRITE_BATCH,
        )
        body = QuoteAssert.success(response)

        # 3. 响应校验：verStatus 不校验
        assert body["body"]["total"] == 1
        items = body["body"]["list"]
        assert len(items) == 1
        item = items[0]
        assert str(item["lineNo"]) == "2"
        assert str(item["areaId"]) == area_id
        assert str(item["itemNo"]) == item_no
        assert item["verResult"] == "导入成功"

        # 4. 数量：目标 0 -> 1，全表/区域启用数 +1
        assert count_active_whitelist(db) == global_before + 1, (
            f"导入后全表启用数应 +1：执行前 {global_before}，"
            f"执行后 {count_active_whitelist(db)}"
        )
        area_after = count_active_whitelist_by_area(db, area_id=area_id)
        assert area_after == area_before + 1, (
            f"导入后区域启用数应 +1：执行前 {area_before}，"
            f"执行后 {area_after}"
        )

        # 5. 精准查目标行
        rows = fetch_whitelist_by_item(
            db,
            area_id=area_id,
            item_no=item_no,
        )
        assert len(rows) == 1, (
            f"导入后目标记录应为 1 行：areaId={area_id}，"
            f"itemNo={item_no}，实际 {len(rows)} 行"
        )
        row = rows[0]
        assert row["status"] == 1

        # 6. 与货号主数据比对（不校验 id、create_id/update_id、时间字段）
        master = fetch_item_master(
            db,
            area_id=area_id,
            item_no=item_no,
        )
        for field in (
            "item_name",
            "category_code",
            "category_name",
            "line_code",
            "line_name",
        ):
            assert row[field] == master[field], (
                f"{field} 与货号主数据不一致："
                f"白名单 {row[field]!r}，主数据 {master[field]!r}"
            )

    # ------------------------------------------------------------------
    # A. 入参校验
    # ------------------------------------------------------------------

    @allure.title(
        "生鲜厂商报价系统·导入入参结构校验 "
        "POST /portal/quote/whitelist/importConfirm"
    )
    @pytest.mark.parametrize(
        ("name", "payload", "expected_status", "expected_code"),
        STRUCTURE_CASES,
    )
    def test_导入入参结构校验(
        self,
        name: str,
        payload,
        expected_status: int,
        expected_code: str | None,
        quote_whitelist_interface: WhitelistInterface,
        module_db_client,
        import_confirm_enabled,
    ) -> None:
        """不传 body、null body、空数组、null 元素的结构校验。"""
        db = module_db_client("fresh_produce_supplier_quotation")
        before = count_active_whitelist(db)

        if payload == "__NO_BODY__":
            response = _import(quote_whitelist_interface)
        elif payload == "__NULL_BODY__":
            response = _import(quote_whitelist_interface, raw_body="null")
        else:
            response = _import(quote_whitelist_interface, payload=payload)

        assert response.status_code == expected_status, (
            f"{name}: HTTP 状态不符，响应：{response.text}"
        )
        assert_response_time_from_response(
            response,
            ApiCategory.WRITE_BATCH,
        )
        if expected_status == 400:
            assert response.json().get("status") == 400
        if expected_code is not None:
            body = response.json()
            assert body.get("rsCode") == expected_code, f"{name}: {response.text}"
            assert body.get("body") is None

        after = count_active_whitelist(db)
        assert after == before, (
            f"{name}: 非法结构不应改变数据，执行前 {before}，执行后 {after}"
        )

    @allure.title(
        "生鲜厂商报价系统·导入条目带额外字段 "
        "POST /portal/quote/whitelist/importConfirm"
    )
    @pytest.mark.parametrize(
        "import_confirm_case_target",
        [("1", "4267689")],
        indirect=True,
    )
    def test_导入条目带额外字段(
        self,
        quote_whitelist_interface: WhitelistInterface,
        module_db_client,
        import_confirm_case_target: dict,
    ) -> None:
        """未知字段当前被忽略，正常导入。"""
        db = module_db_client("fresh_produce_supplier_quotation")
        before = count_active_whitelist(db)

        payload = [_item(fakeField="fakeValue")]
        response = quote_whitelist_interface.import_confirm(payload)
        ApiAssert.status_code(response, 200)
        assert_response_time_from_response(
            response,
            ApiCategory.WRITE_BATCH,
        )
        QuoteAssert.success(response)

        rows = fetch_whitelist_by_item(db, area_id="1", item_no="4267689")
        assert len(rows) == 1
        assert rows[0]["status"] == 1
        assert count_active_whitelist(db) == before + 1

    @allure.title(
        "生鲜厂商报价系统·导入条目类型宽松 "
        "POST /portal/quote/whitelist/importConfirm"
    )
    @pytest.mark.parametrize(
        ("name", "overrides"),
        [
            ("itemNo_int", {"itemNo": 4267689}),
            ("areaId_int", {"areaId": 1}),
        ],
    )
    @pytest.mark.parametrize(
        "import_confirm_case_target",
        [("1", "4267689")],
        indirect=True,
    )
    def test_导入条目类型宽松(
        self,
        name: str,
        overrides: dict,
        quote_whitelist_interface: WhitelistInterface,
        module_db_client,
        import_confirm_case_target: dict,
    ) -> None:
        """当前类型宽松，int/字符串会被接受；疑似缺陷，仅记录行为。"""
        db = module_db_client("fresh_produce_supplier_quotation")
        before = count_active_whitelist(db)

        payload = [_item(**overrides)]
        response = quote_whitelist_interface.import_confirm(payload)
        ApiAssert.status_code(response, 200)
        assert_response_time_from_response(
            response,
            ApiCategory.WRITE_BATCH,
        )
        QuoteAssert.success(response)

        rows = fetch_whitelist_by_item(db, area_id="1", item_no="4267689")
        assert len(rows) == 1, f"{name}: 类型转换后仍应导入"
        assert count_active_whitelist(db) == before + 1

    @allure.title(
        "生鲜厂商报价系统·导入缺货号或区域 "
        "POST /portal/quote/whitelist/importConfirm"
    )
    @pytest.mark.parametrize("field", ["itemNo", "areaId"])
    def test_导入缺货号或区域(
        self,
        field: str,
        quote_whitelist_interface: WhitelistInterface,
        module_db_client,
        import_confirm_enabled,
    ) -> None:
        """缺货号/区域时接口整体 200，但条目级校验失败，不写库。"""
        db = module_db_client("fresh_produce_supplier_quotation")
        before = count_active_whitelist(db)

        response = quote_whitelist_interface.import_confirm([_without(field)])
        ApiAssert.status_code(response, 200)
        assert_response_time_from_response(
            response,
            ApiCategory.WRITE_BATCH,
        )
        body = QuoteAssert.success(response)
        item = body["body"]["list"][0]
        assert item["verStatus"] == 0
        assert "不存在" in item["verResult"]

        assert count_active_whitelist(db) == before

    # ------------------------------------------------------------------
    # B. 业务校验（实际行为可接受的部分）
    # ------------------------------------------------------------------

    @allure.title(
        "生鲜厂商报价系统·导入货号不存在 "
        "POST /portal/quote/whitelist/importConfirm"
    )
    def test_导入货号不存在(
        self,
        quote_whitelist_interface: WhitelistInterface,
        module_db_client,
        import_confirm_enabled,
    ) -> None:
        db = module_db_client("fresh_produce_supplier_quotation")
        before = count_active_whitelist(db)

        response = quote_whitelist_interface.import_confirm(
            [_item(itemNo="999999999")]
        )
        ApiAssert.status_code(response, 200)
        assert_response_time_from_response(
            response,
            ApiCategory.WRITE_BATCH,
        )
        body = QuoteAssert.success(response)
        item = body["body"]["list"][0]
        assert item["verStatus"] == 0
        assert "不存在" in item["verResult"]

        assert count_active_whitelist(db) == before

    @allure.title(
        "生鲜厂商报价系统·导入非法区域 "
        "POST /portal/quote/whitelist/importConfirm"
    )
    def test_导入非法区域(
        self,
        quote_whitelist_interface: WhitelistInterface,
        module_db_client,
        import_confirm_enabled,
    ) -> None:
        db = module_db_client("fresh_produce_supplier_quotation")
        before = count_active_whitelist(db)

        response = quote_whitelist_interface.import_confirm(
            [_item(areaId="999")]
        )
        ApiAssert.status_code(response, 200)
        assert_response_time_from_response(
            response,
            ApiCategory.WRITE_BATCH,
        )
        body = QuoteAssert.success(response)
        item = body["body"]["list"][0]
        assert item["verStatus"] == 0
        assert "区域" in item["verResult"] or "权限" in item["verResult"]

        assert count_active_whitelist(db) == before

    @allure.title(
        "生鲜厂商报价系统·导入同批重复货号 "
        "POST /portal/quote/whitelist/importConfirm"
    )
    @pytest.mark.parametrize(
        "import_confirm_case_target",
        [("1", "4267689")],
        indirect=True,
    )
    def test_导入同批重复货号(
        self,
        quote_whitelist_interface: WhitelistInterface,
        module_db_client,
        import_confirm_case_target: dict,
    ) -> None:
        db = module_db_client("fresh_produce_supplier_quotation")
        before = count_active_whitelist(db)

        response = quote_whitelist_interface.import_confirm([_item(), _item()])
        ApiAssert.status_code(response, 200)
        assert_response_time_from_response(
            response,
            ApiCategory.WRITE_BATCH,
        )
        body = QuoteAssert.success(response)
        results = body["body"]["list"]
        assert len(results) == 2
        assert "成功" in results[0]["verResult"]
        assert "已存在" in results[1]["verResult"]

        rows = fetch_whitelist_by_item(db, area_id="1", item_no="4267689")
        assert len(rows) == 1
        assert count_active_whitelist(db) == before + 1

    # ------------------------------------------------------------------
    # C. 幂等 / 并发
    # ------------------------------------------------------------------

    @allure.title(
        "生鲜厂商报价系统·导入幂等重复导入 "
        "POST /portal/quote/whitelist/importConfirm"
    )
    @pytest.mark.parametrize(
        "import_confirm_case_target",
        [("1", "4267689")],
        indirect=True,
    )
    def test_导入幂等重复导入(
        self,
        quote_whitelist_interface: WhitelistInterface,
        module_db_client,
        import_confirm_case_target: dict,
    ) -> None:
        db = module_db_client("fresh_produce_supplier_quotation")
        before = count_active_whitelist(db)
        payload = [_item()]

        first = quote_whitelist_interface.import_confirm(payload)
        ApiAssert.status_code(first, 200)
        assert_response_time_from_response(first, ApiCategory.WRITE_BATCH)
        QuoteAssert.success(first)

        second = quote_whitelist_interface.import_confirm(payload)
        ApiAssert.status_code(second, 200)
        assert_response_time_from_response(second, ApiCategory.WRITE_BATCH)
        second_body = QuoteAssert.success(second)
        assert "已存在" in second_body["body"]["list"][0]["verResult"]

        rows = fetch_whitelist_by_item(db, area_id="1", item_no="4267689")
        assert len(rows) == 1
        assert count_active_whitelist(db) == before + 1

    @allure.title(
        "生鲜厂商报价系统·导入并发幂等 "
        "POST /portal/quote/whitelist/importConfirm"
    )
    @pytest.mark.parametrize(
        "import_confirm_case_target",
        [("1", "4267689")],
        indirect=True,
    )
    def test_导入并发幂等(
        self,
        quote_whitelist_interface: WhitelistInterface,
        module_db_client,
        import_confirm_case_target: dict,
    ) -> None:
        db = module_db_client("fresh_produce_supplier_quotation")
        before = count_active_whitelist(db)
        payload = [_item()]

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [
                pool.submit(
                    quote_whitelist_interface.import_confirm,
                    payload,
                )
                for _ in range(2)
            ]
            responses = [future.result() for future in futures]

        for response in responses:
            ApiAssert.status_code(response, 200)
            assert_response_time_from_response(
                response,
                ApiCategory.WRITE_BATCH,
            )

        rows = fetch_whitelist_by_item(db, area_id="1", item_no="4267689")
        assert len(rows) == 1
        assert count_active_whitelist(db) == before + 1

    # ------------------------------------------------------------------
    # D. 隔离
    # ------------------------------------------------------------------

    @allure.title(
        "生鲜厂商报价系统·导入区域隔离 "
        "POST /portal/quote/whitelist/importConfirm"
    )
    @pytest.mark.parametrize(
        "import_confirm_case_target",
        [("1", "4267689")],
        indirect=True,
    )
    def test_导入区域隔离(
        self,
        quote_whitelist_interface: WhitelistInterface,
        module_db_client,
        import_confirm_case_target: dict,
    ) -> None:
        db = module_db_client("fresh_produce_supplier_quotation")
        area1_before = count_active_whitelist_by_area(db, area_id="1")
        area2_before = count_active_whitelist_by_area(db, area_id="2")
        other_before = fetch_whitelist_by_item(
            db, area_id="1", item_no="3505095"
        )

        response = quote_whitelist_interface.import_confirm([_item()])
        ApiAssert.status_code(response, 200)
        assert_response_time_from_response(
            response,
            ApiCategory.WRITE_BATCH,
        )
        QuoteAssert.success(response)

        assert count_active_whitelist_by_area(db, area_id="1") == area1_before + 1
        assert count_active_whitelist_by_area(db, area_id="2") == area2_before

        other_after = fetch_whitelist_by_item(
            db, area_id="1", item_no="3505095"
        )
        assert [row["status"] for row in other_after] == [
            row["status"] for row in other_before
        ]

    # ------------------------------------------------------------------
    # E. 权限 / 安全
    # ------------------------------------------------------------------

    @allure.title(
        "生鲜厂商报价系统·未登录导入 "
        "POST /portal/quote/whitelist/importConfirm"
    )
    @pytest.mark.parametrize(
        "import_confirm_case_target",
        [("1", "4267689")],
        indirect=True,
    )
    def test_未登录导入(
        self,
        quote_whitelist_unauth_client,
        module_db_client,
        import_confirm_case_target: dict,
    ) -> None:
        db = module_db_client("fresh_produce_supplier_quotation")
        before = count_active_whitelist(db)

        response = quote_whitelist_unauth_client.request(
            "POST",
            IMPORT_CONFIRM_PATH,
            payload=[_item()],
        )
        assert response.status_code in {200, 401, 403}, response.text
        assert_response_time_from_response(
            response,
            ApiCategory.WRITE_BATCH,
        )
        if response.status_code == 200:
            content_type = response.headers.get("Content-Type", "").lower()
            if "json" in content_type:
                assert (
                    response.json().get("rsCode")
                    != QuoteAssert.SUCCESS_CODE
                )
            else:
                assert (
                    "login" in response.url.lower()
                    or "<html" in response.text.lower()
                )

        rows = fetch_whitelist_by_item(db, area_id="1", item_no="4267689")
        assert len(rows) == 0
        assert count_active_whitelist(db) == before

    @allure.title(
        "生鲜厂商报价系统·导入 SQL 注入货号 "
        "POST /portal/quote/whitelist/importConfirm"
    )
    def test_导入SQL注入货号(
        self,
        quote_whitelist_interface: WhitelistInterface,
        module_db_client,
        import_confirm_enabled,
    ) -> None:
        db = module_db_client("fresh_produce_supplier_quotation")
        before = count_active_whitelist(db)

        response = quote_whitelist_interface.import_confirm(
            [_item(itemNo="4267689' OR '1'='1")]
        )
        ApiAssert.status_code(response, 200)
        assert_response_time_from_response(
            response,
            ApiCategory.WRITE_BATCH,
        )
        body = QuoteAssert.success(response)
        item = body["body"]["list"][0]
        assert item["verStatus"] == 0
        assert "不存在" in item["verResult"]

        assert count_active_whitelist(db) == before
