"""白名单删除接口 - 单接口用例。"""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor

import allure
import pytest

from core.assertion import ApiAssert
from core.performance import ApiCategory, assert_response_time_from_response
from fixtures.quote_assertions import QuoteAssert
from fixtures.quote_db_helpers import (
    WHITELIST_DELETED_STATUS,
    count_active_whitelist,
    fetch_latest_whitelist_by_item,
    fetch_whitelist_row_by_id,
)
from interface.pc.fresh_produce_supplier_quotation.whitelist_interface import (
    WhitelistInterface,
)

DELETE_PATH = "/portal/quote/whitelist/delete"

# 删除接口的业务错误码（2026-12-03 实测）：
# 空数组 / 不存在的 id / null / 负数 / 0 都返回这个码
DELETE_NOT_FOUND_CODE = "rtmart-quote-portal-030301"

# 删除接口入参矩阵，每一项是 (name, payload, expected_status, expected_code)：
# - name：子场景名，只用于失败信息
# - payload：实际发给接口的 body
# - expected_status：期望的 HTTP 状态码
# - expected_code：HTTP 200 时期望的业务码；None 表示只校验 HTTP 状态
#
# 按四类入参场景组织：
# 1. 不传 BODY
# 2. 缺失参数：body 是空数组，没有要删除的 id
# 3. 缺失参数值：id 槽位存在，但值为 null
# 4. 虚假参数：body 元素是带假字段的对象，结构不合法
#
# 另外保留请求体结构/类型异常作为补充。
INVALID_DELETE_PAYLOADS = [
    # 1. 不传 BODY
    ("no_body", "__NO_BODY__", 400, None),
    # 2. 缺失参数
    ("missing_param", [], 200, DELETE_NOT_FOUND_CODE),
    # 3. 缺失参数值
    ("missing_value", [None], 200, DELETE_NOT_FOUND_CODE),
    # 4. 虚假参数（body 内构造假字段）
    ("fake_body_param", [{"id": 1, "fake": "fakeValue"}], 400, None),
    # 补充：请求体结构/类型异常
    ("null_body", "__NULL_BODY__", 400, None),
    ("object_body", {}, 400, None),
    ("string_body", "abc", 400, None),
    ("number_body", 123, 400, None),
    ("non_numeric_id", ["abc"], 400, None),
    ("negative_id", [-1], 200, DELETE_NOT_FOUND_CODE),
    ("zero_id", [0], 200, DELETE_NOT_FOUND_CODE),
]

SQL_INJECTION_IDS = [
    "152 OR 1=1",
    "152' OR '1'='1",
    "152; DROP TABLE non_win_item_whitelist; --",
]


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

        # 删除前：全表启用数 + 区域列表总数
        active_before = count_active_whitelist(db)
        list_before_response = quote_whitelist_interface.query_list(
            area_id=area_id,
            page_no=1,
            page_size=1,
        )
        ApiAssert.status_code(list_before_response, 200)
        assert_response_time_from_response(
            list_before_response,
            ApiCategory.READ_LIST,
        )
        list_before = QuoteAssert.success(list_before_response)
        total_before = list_before["body"]["total"]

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

        # 删除后：全表启用数减 1
        active_after = count_active_whitelist(db)
        assert active_after == active_before - 1, (
            f"删除后启用记录数应减 1：删除前 {active_before}，"
            f"删除后 {active_after}"
        )

        # 删除后：区域列表总数减 1
        list_after_response = quote_whitelist_interface.query_list(
            area_id=area_id,
            page_no=1,
            page_size=1,
        )
        ApiAssert.status_code(list_after_response, 200)
        assert_response_time_from_response(
            list_after_response,
            ApiCategory.READ_LIST,
        )
        list_after = QuoteAssert.success(list_after_response)
        total_after = list_after["body"]["total"]
        assert total_after == total_before - 1, (
            f"删除后列表总数应减 1：删除前 {total_before}，"
            f"删除后 {total_after}"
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

    @allure.title(
        "生鲜厂商报价系统·删除后审计字段变化 "
        "POST /portal/quote/whitelist/delete"
    )
    def test_删除后审计字段变化(
        self,
        quote_whitelist_interface: WhitelistInterface,
        module_db_client,
        whitelist_delete_case: int,
    ) -> None:
        db = module_db_client("fresh_produce_supplier_quotation")
        active_before = count_active_whitelist(db)
        before = fetch_whitelist_row_by_id(db, whitelist_delete_case)
        assert before is not None and before["status"] == 1, (
            f"删除前记录状态异常：id={whitelist_delete_case}"
        )

        # MySQL datetime 是秒级，等待跨秒后再删，确保 update_time 可比较
        time.sleep(1.1)

        delete_response = quote_whitelist_interface.delete(
            [whitelist_delete_case]
        )
        ApiAssert.status_code(delete_response, 200)
        assert_response_time_from_response(
            delete_response,
            ApiCategory.WRITE_UPDATE,
        )
        QuoteAssert.success(delete_response)

        active_after = count_active_whitelist(db)
        assert active_after == active_before - 1, (
            f"删除后启用记录数应减 1：执行前 {active_before}，"
            f"执行后 {active_after}"
        )

        after = fetch_whitelist_row_by_id(db, whitelist_delete_case)
        assert after is not None, f"删除后记录不应消失：id={whitelist_delete_case}"
        assert after["status"] == WHITELIST_DELETED_STATUS
        assert after["create_time"] == before["create_time"], (
            f"删除后 create_time 不应变化：{before['create_time']} -> "
            f"{after['create_time']}"
        )
        assert after["update_time"] > before["update_time"], (
            f"删除后 update_time 应更新：{before['update_time']} -> "
            f"{after['update_time']}"
        )

    @allure.title(
        "生鲜厂商报价系统·删除后跨区域同货号不受影响 "
        "POST /portal/quote/whitelist/delete"
    )
    def test_删除后跨区域同货号不受影响(
        self,
        quote_whitelist_interface: WhitelistInterface,
        module_db_client,
        cross_area_whitelist_pair: dict,
    ) -> None:
        db = module_db_client("fresh_produce_supplier_quotation")
        pair = cross_area_whitelist_pair
        active_before = count_active_whitelist(db)

        delete_response = quote_whitelist_interface.delete(
            [pair["delete_id"]]
        )
        ApiAssert.status_code(delete_response, 200)
        assert_response_time_from_response(
            delete_response,
            ApiCategory.WRITE_UPDATE,
        )
        QuoteAssert.success(delete_response)

        active_after = count_active_whitelist(db)
        assert active_after == active_before - 1, (
            f"删除后启用记录数应减 1：执行前 {active_before}，"
            f"执行后 {active_after}"
        )

        # 被删的一条是软删
        deleted = fetch_whitelist_row_by_id(db, pair["delete_id"])
        assert deleted is not None
        assert deleted["status"] == WHITELIST_DELETED_STATUS

        # 另一区域的同货号不受影响
        keep_response = quote_whitelist_interface.query_list(
            area_id=pair["keep_area_id"],
            item_no=pair["item_no"],
            page_no=1,
            page_size=100,
        )
        ApiAssert.status_code(keep_response, 200)
        assert_response_time_from_response(
            keep_response,
            ApiCategory.READ_LIST,
        )
        keep_body = QuoteAssert.success(keep_response)
        assert any(
            str(item["id"]) == str(pair["keep_id"])
            for item in keep_body["body"]["list"]
        ), (
            f"删除区域 {pair['delete_area_id']} 的记录后，"
            f"区域 {pair['keep_area_id']} 的同货号不应受影响："
            f"itemNo={pair['item_no']}"
        )

        keep_row = fetch_whitelist_row_by_id(db, pair["keep_id"])
        assert keep_row is not None and keep_row["status"] == 1

    @allure.title(
        "生鲜厂商报价系统·批量删除包含不存在的 id "
        "POST /portal/quote/whitelist/delete"
    )
    def test_批量删除包含不存在的id(
        self,
        quote_whitelist_interface: WhitelistInterface,
        module_db_client,
        whitelist_delete_case: int,
    ) -> None:
        db = module_db_client("fresh_produce_supplier_quotation")
        nonexistent_id = 999999999
        active_before = count_active_whitelist(db)

        response = quote_whitelist_interface.delete(
            [whitelist_delete_case, nonexistent_id]
        )
        ApiAssert.status_code(response, 200)
        assert_response_time_from_response(
            response,
            ApiCategory.WRITE_BATCH,
        )

        active_after = count_active_whitelist(db)
        assert active_after == active_before - 1, (
            f"批量删除后启用记录数应减 1：执行前 {active_before}，"
            f"执行后 {active_after}"
        )

        payload = response.json()
        target = fetch_whitelist_row_by_id(db, whitelist_delete_case)
        assert target is not None

        # 2026-12-02 实测：不存在的 id 被忽略，存在的记录正常软删
        assert payload.get("rsCode") == QuoteAssert.SUCCESS_CODE, (
            f"批量删除包含不存在 id 时应返回成功，实际：{response.text}"
        )
        assert target["status"] == WHITELIST_DELETED_STATUS, (
            "批量删除后存在的记录应被软删"
        )

    @allure.title(
        "生鲜厂商报价系统·并发删除同一条记录 "
        "POST /portal/quote/whitelist/delete"
    )
    def test_并发删除同一条记录(
        self,
        quote_whitelist_interface: WhitelistInterface,
        module_db_client,
        whitelist_delete_case: int,
    ) -> None:
        db = module_db_client("fresh_produce_supplier_quotation")
        active_before = count_active_whitelist(db)

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [
                pool.submit(
                    quote_whitelist_interface.delete,
                    [whitelist_delete_case],
                )
                for _ in range(2)
            ]
            responses = [future.result() for future in futures]

        for response in responses:
            ApiAssert.status_code(response, 200)
            assert_response_time_from_response(
                response,
                ApiCategory.WRITE_UPDATE,
            )

        active_after = count_active_whitelist(db)
        assert active_after == active_before - 1, (
            f"并发删除同一条记录应只减 1：执行前 {active_before}，"
            f"执行后 {active_after}"
        )

        successes = [
            response
            for response in responses
            if response.json().get("rsCode") == QuoteAssert.SUCCESS_CODE
        ]
        assert successes, "并发删除至少应有一次业务成功"

        row = fetch_whitelist_row_by_id(db, whitelist_delete_case)
        assert row is not None
        assert row["status"] == WHITELIST_DELETED_STATUS


    @allure.title(
        "生鲜厂商报价系统·删除不存在的数据 "
        "POST /portal/quote/whitelist/delete"
    )
    def test_删除不存在的数据(
        self,
        quote_whitelist_interface: WhitelistInterface,
        module_db_client,
    ) -> None:
        db = module_db_client("fresh_produce_supplier_quotation")
        before = count_active_whitelist(db)

        response = quote_whitelist_interface.delete([999999999])
        ApiAssert.status_code(response, 200)
        assert_response_time_from_response(
            response,
            ApiCategory.WRITE_UPDATE,
        )
        payload = response.json()
        assert payload.get("rsCode") == DELETE_NOT_FOUND_CODE, response.text
        assert payload.get("body") is None

        after = count_active_whitelist(db)
        assert after == before, (
            f"删除不存在的 id 不应改变数据：执行前 {before}，执行后 {after}"
        )

    @allure.title(
        "生鲜厂商报价系统·删除入参校验 "
        "POST /portal/quote/whitelist/delete"
    )
    @pytest.mark.parametrize(
        ("name", "payload", "expected_status", "expected_code"),
        INVALID_DELETE_PAYLOADS,
    )
    def test_删除入参校验(
        self,
        name: str,
        payload,
        expected_status: int,
        expected_code: str | None,
        quote_whitelist_interface: WhitelistInterface,
        module_db_client,
    ) -> None:
        """按四类入参场景验证删除接口不会误删数据。

        INVALID_DELETE_PAYLOADS 里的每一项就是一条子用例：
        1. 不传 BODY
        2. 缺失参数：空数组
        3. 缺失参数值：[null]
        4. 虚假参数：body 元素带假字段

        每条子用例都做三层断言：
        1. HTTP 状态码符合预期
        2. HTTP 200 时，业务码必须是约定的错误码，body 必须为空
        3. 执行前后全表启用数不变，证明非法入参没有删掉任何数据
        """
        db = module_db_client("fresh_produce_supplier_quotation")

        # 执行前先查一次全表启用数，作为“数据是否被改动”的基线
        before = count_active_whitelist(db)
        if payload == "__NO_BODY__":
            # 1. 不传 BODY：request_api 不传 payload，也不传 raw_body
            response = quote_whitelist_interface.request_api(
                "POST",
                DELETE_PATH,
            )
        elif payload == "__NULL_BODY__":
            # 补充：JSON null body，用 raw_body="null" 构造
            response = quote_whitelist_interface.request_api(
                "POST",
                DELETE_PATH,
                raw_body="null",
            )
        else:
            response = quote_whitelist_interface.request_api(
                "POST",
                DELETE_PATH,
                payload=payload,
            )

        # 断言 1：HTTP 状态码
        assert response.status_code == expected_status, (
            f"{name}: HTTP 状态不符，响应：{response.text}"
        )
        assert_response_time_from_response(
            response,
            ApiCategory.WRITE_UPDATE,
        )

        # 断言 2：HTTP 200 时才校验业务码；
        # 400 是 Spring 的默认错误结构，没有 rsCode 字段
        if expected_code is not None:
            body = response.json()
            assert body.get("rsCode") == expected_code, f"{name}: {response.text}"
            assert body.get("body") is None

        # 断言 3：执行后再查一次全表启用数，必须和基线一致
        after = count_active_whitelist(db)
        assert after == before, (
            f"{name}: 非法入参不应改变数据，"
            f"执行前 {before} 条，执行后 {after} 条"
        )

    @allure.title(
        "生鲜厂商报价系统·删除虚假查询参数 "
        "POST /portal/quote/whitelist/delete"
    )
    def test_删除虚假查询参数(
        self,
        quote_whitelist_interface: WhitelistInterface,
        module_db_client,
        whitelist_delete_case: int,
    ) -> None:
        """有效 body 之外再带一个不存在的 query 参数。

        2026-12-03 实测：后端忽略未知 query 参数，正常删除。
        这里验证虚假参数不会让接口报错，也不影响正常删除。
        """
        db = module_db_client("fresh_produce_supplier_quotation")
        active_before = count_active_whitelist(db)

        response = quote_whitelist_interface.request_api(
            "POST",
            DELETE_PATH,
            payload=[whitelist_delete_case],
            params={"fakeParam": "fakeValue"},
        )
        ApiAssert.status_code(response, 200)
        assert_response_time_from_response(
            response,
            ApiCategory.WRITE_UPDATE,
        )
        QuoteAssert.success(response)

        active_after = count_active_whitelist(db)
        assert active_after == active_before - 1, (
            f"带虚假 query 参数时仍应正常删除 1 条："
            f"执行前 {active_before}，执行后 {active_after}"
        )

        row = fetch_whitelist_row_by_id(db, whitelist_delete_case)
        assert row is not None
        assert row["status"] == WHITELIST_DELETED_STATUS

    @allure.title(
        "生鲜厂商报价系统·删除接口 SQL 注入 "
        "POST /portal/quote/whitelist/delete"
    )
    @pytest.mark.parametrize("injected_id", SQL_INJECTION_IDS)
    def test_删除SQL注入(
        self,
        injected_id: str,
        quote_whitelist_interface: WhitelistInterface,
        module_db_client,
    ) -> None:
        db = module_db_client("fresh_produce_supplier_quotation")
        before = count_active_whitelist(db)

        response = quote_whitelist_interface.request_api(
            "POST",
            DELETE_PATH,
            payload=[injected_id],
        )
        assert response.status_code == 400, (
            f"SQL 注入入参应被拒绝，响应：{response.text}"
        )
        assert_response_time_from_response(
            response,
            ApiCategory.WRITE_UPDATE,
        )

        # 计数查询本身也能证明表结构未被破坏
        after = count_active_whitelist(db)
        assert after == before, (
            f"SQL 注入不应改变数据：执行前 {before}，执行后 {after}"
        )

    @allure.title(
        "生鲜厂商报价系统·未登录删除 "
        "POST /portal/quote/whitelist/delete"
    )
    def test_未登录删除(
        self,
        quote_whitelist_unauth_client,
        module_db_client,
        whitelist_delete_case: int,
    ) -> None:
        db = module_db_client("fresh_produce_supplier_quotation")
        active_before = count_active_whitelist(db)

        response = quote_whitelist_unauth_client.request(
            "POST",
            DELETE_PATH,
            payload=[whitelist_delete_case],
        )
        assert response.status_code in {200, 401, 403}, response.text
        assert_response_time_from_response(
            response,
            ApiCategory.WRITE_UPDATE,
        )
        if response.status_code == 200:
            content_type = response.headers.get("Content-Type", "").lower()
            if "json" in content_type:
                payload = response.json()
                assert payload.get("rsCode") != QuoteAssert.SUCCESS_CODE, (
                    f"未登录不应删除成功：{response.text}"
                )
            else:
                # 未登录会被重定向到 SSO 登录页（text/html）
                assert (
                    "login" in response.url.lower()
                    or "<html" in response.text.lower()
                ), f"未登录请求未被拒绝，响应：{response.text[:200]}"

        active_after = count_active_whitelist(db)
        assert active_after == active_before, (
            f"未登录删除不应改变数据：执行前 {active_before}，"
            f"执行后 {active_after}"
        )

        row = fetch_whitelist_row_by_id(db, whitelist_delete_case)
        assert row is not None
        assert row["status"] == 1, "未登录删除后数据不应发生变化"
