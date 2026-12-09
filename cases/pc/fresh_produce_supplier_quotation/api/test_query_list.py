"""白名单查询接口 - 单接口用例。"""

from __future__ import annotations

import allure
import pytest

from core.assertion import ApiAssert
from core.performance import ApiCategory, assert_response_time_from_response
from fixtures.quote_assertions import QuoteAssert
from fixtures.quote_db_helpers import (
    assert_whitelist_matches,
    count_active_whitelist,
    count_whitelist,
    fetch_whitelist_page,
)
from interface.pc.fresh_produce_supplier_quotation.whitelist_interface import (
    WhitelistInterface,
)

QUERY_PATH = "/portal/quote/whitelist/queryList"


def _request(interface, payload=None, raw_body=None):
    return interface.request_api(
        "POST",
        QUERY_PATH,
        payload=payload,
        raw_body=raw_body,
    )


def _assert_query_success(
    response,
    expected_total: int,
    page_no: int | None = None,
    page_size: int | None = None,
) -> dict:
    ApiAssert.status_code(response, 200)
    assert_response_time_from_response(response, ApiCategory.READ_LIST)
    body = QuoteAssert.success(response)
    data = body["body"]
    assert data["total"] == expected_total, (
        f"total 不一致：期望 {expected_total}，实际 {data['total']}"
    )
    if page_no is not None:
        assert data["pageNo"] == page_no, data
    if page_size is not None:
        assert data["pageSize"] == page_size, data
    return data


@pytest.fixture
def query_db_guard(module_db_client):
    """查询是只读接口，执行前后白名单启用数不变。"""
    db = module_db_client("fresh_produce_supplier_quotation")
    before = count_active_whitelist(db)
    yield
    after = count_active_whitelist(db)
    assert after == before, f"查询不应写库：执行前 {before}，执行后 {after}"


@pytest.fixture
def query_paged_area(module_db_client):
    """取一个有足够数据的分页区域。"""
    db = module_db_client("fresh_produce_supplier_quotation")
    rows = db.fetch_all(
        "SELECT area_id, COUNT(*) AS total FROM non_win_item_whitelist "
        "WHERE status = 1 GROUP BY area_id HAVING total >= 20 "
        "ORDER BY total DESC"
    )
    if not rows:
        pytest.skip("没有启用记录数 >= 20 的区域")
    return str(rows[0]["area_id"]), int(rows[0]["total"])


@pytest.fixture
def query_active_row(module_db_client):
    """取一条启用白名单记录。"""
    db = module_db_client("fresh_produce_supplier_quotation")
    rows = db.fetch_all(
        "SELECT area_id, item_no FROM non_win_item_whitelist "
        "WHERE status = 1 ORDER BY id LIMIT 1"
    )
    if not rows:
        pytest.skip("白名单没有启用记录")
    return str(rows[0]["area_id"]), str(rows[0]["item_no"])


@pytest.fixture
def query_soft_deleted_row(module_db_client):
    """取一条软删记录。"""
    db = module_db_client("fresh_produce_supplier_quotation")
    rows = db.fetch_all(
        "SELECT area_id, item_no FROM non_win_item_whitelist "
        "WHERE status = 9 LIMIT 1"
    )
    if not rows:
        pytest.skip("白名单没有软删记录")
    return str(rows[0]["area_id"]), str(rows[0]["item_no"])


@pytest.fixture
def query_cross_area_item(module_db_client, area_mapping):
    """找「区域 A + 只属于区域 B 的货号」。

    同时要求该货号在区域 A 的主数据不存在、白名单也没有启用记录。
    """
    db = module_db_client("fresh_produce_supplier_quotation")
    items = db.fetch_all(
        "SELECT area_id, item_no FROM items WHERE status = 1 ORDER BY id"
    )
    for row in items:
        actual_area = str(row["area_id"])
        item_no = str(row["item_no"])
        for area_id in area_mapping:
            if str(area_id) == actual_area:
                continue
            master = db.fetch_value(
                "SELECT COUNT(*) FROM items "
                "WHERE area_id = %s AND item_no = %s",
                (str(area_id), item_no),
            )
            whitelist = db.fetch_value(
                "SELECT COUNT(*) FROM non_win_item_whitelist "
                "WHERE area_id = %s AND item_no = %s AND status = 1",
                (str(area_id), item_no),
            )
            if int(master or 0) == 0 and int(whitelist or 0) == 0:
                return {"area_id": str(area_id), "item_no": item_no}
    pytest.skip("没有可用于跨区域空结果的货号")


@allure.feature("生鲜厂商报价系统")
class TestWhitelistQueryList:
    @pytest.mark.smoke
    @allure.title(
        "生鲜厂商报价系统·查询白名单列表 "
        "POST /portal/quote/whitelist/queryList"
    )
    def test_查询白名单列表(
        self,
        quote_whitelist_interface: WhitelistInterface,
        query_paged_area,
        query_db_guard,
    ) -> None:
        area_id, db_total = query_paged_area

        response = quote_whitelist_interface.query_list(
            area_id=area_id,
            page_no=1,
            page_size=100,
        )
        data = _assert_query_success(response, db_total, 1, 100)
        items = QuoteAssert.whitelist_items(response, require_non_empty=True)
        assert items
        assert len(items) == min(100, db_total)
        assert all(str(item["areaId"]) == area_id for item in items)

    @allure.title(
        "生鲜厂商报价系统·查询白名单正常分页大小 "
        "POST /portal/quote/whitelist/queryList"
    )
    @pytest.mark.parametrize("page_size", [10, 20, 100])
    def test_查询白名单正常分页大小(
        self,
        page_size: int,
        quote_whitelist_interface: WhitelistInterface,
        query_paged_area,
        query_db_guard,
    ) -> None:
        area_id, db_total = query_paged_area

        data = _assert_query_success(
            quote_whitelist_interface.query_list(
                area_id=area_id,
                page_no=1,
                page_size=page_size,
            ),
            db_total,
            1,
            page_size,
        )
        assert len(data["list"]) == min(page_size, db_total)

    @pytest.mark.smoke
    @allure.title(
        "生鲜厂商报价系统·按商品编码查询白名单与数据库一致性_精准搜索 "
        "POST /portal/quote/whitelist/queryList"
    )
    def test_按商品编码查询白名单_数据库一致性(
        self,
        quote_whitelist_interface: WhitelistInterface,
        module_db_client,
        query_active_row,
        query_db_guard,
    ) -> None:
        area_id, item_no = query_active_row
        db = module_db_client("fresh_produce_supplier_quotation")
        db_total = count_whitelist(db, area_id=area_id, item_no=item_no)
        assert db_total >= 1

        response = quote_whitelist_interface.query_list(
            area_id=area_id,
            item_no=item_no,
            page_no=1,
            page_size=100,
        )
        _assert_query_success(response, db_total, 1, 100)
        api_items = QuoteAssert.whitelist_items(response, require_non_empty=True)

        db_rows = fetch_whitelist_page(
            db,
            area_id=area_id,
            item_no=item_no,
            page_no=1,
            page_size=100,
        )
        assert_whitelist_matches(api_items, db_rows)

    @allure.title(
        "生鲜厂商报价系统·查询白名单分页 "
        "POST /portal/quote/whitelist/queryList"
    )
    def test_查询白名单分页(
        self,
        quote_whitelist_interface: WhitelistInterface,
        query_paged_area,
        query_db_guard,
    ) -> None:
        area_id, db_total = query_paged_area
        page_size = 10
        last_page = (db_total + page_size - 1) // page_size

        page1 = _assert_query_success(
            quote_whitelist_interface.query_list(
                area_id=area_id, page_no=1, page_size=page_size
            ),
            db_total,
            1,
            page_size,
        )
        page2 = _assert_query_success(
            quote_whitelist_interface.query_list(
                area_id=area_id, page_no=2, page_size=page_size
            ),
            db_total,
            2,
            page_size,
        )

        ids1 = [item["id"] for item in page1["list"]]
        ids2 = [item["id"] for item in page2["list"]]
        assert ids1 == sorted(ids1)
        assert not set(ids1) & set(ids2), "分页数据不应重复"
        if ids1 and ids2:
            assert ids1[-1] < ids2[0], "分页应按 id 升序"

        last = _assert_query_success(
            quote_whitelist_interface.query_list(
                area_id=area_id, page_no=last_page, page_size=page_size
            ),
            db_total,
            last_page,
            page_size,
        )
        expected_last = db_total - (last_page - 1) * page_size
        assert len(last["list"]) == expected_last

        beyond = _assert_query_success(
            quote_whitelist_interface.query_list(
                area_id=area_id, page_no=last_page + 1, page_size=page_size
            ),
            db_total,
            last_page + 1,
            page_size,
        )
        assert beyond["list"] == []

    @allure.title(
        "生鲜厂商报价系统·查询白名单空结果_货号不存在 "
        "POST /portal/quote/whitelist/queryList"
    )
    def test_查询白名单空结果_货号不存在(
        self,
        quote_whitelist_interface: WhitelistInterface,
        query_paged_area,
        query_db_guard,
    ) -> None:
        area_id, _ = query_paged_area

        data = _assert_query_success(
            quote_whitelist_interface.query_list(
                area_id=area_id,
                item_no="999999999",
                page_no=1,
                page_size=10,
            ),
            0,
            1,
            10,
        )
        assert data["list"] == []

    @allure.title(
        "生鲜厂商报价系统·查询白名单空结果_跨区域货号 "
        "POST /portal/quote/whitelist/queryList"
    )
    def test_查询白名单空结果_跨区域货号(
        self,
        quote_whitelist_interface: WhitelistInterface,
        query_cross_area_item,
        query_db_guard,
    ) -> None:
        target = query_cross_area_item

        data = _assert_query_success(
            quote_whitelist_interface.query_list(
                area_id=target["area_id"],
                item_no=target["item_no"],
                page_no=1,
                page_size=10,
            ),
            0,
            1,
            10,
        )
        assert data["list"] == []

    @allure.title(
        "生鲜厂商报价系统·查询白名单不返回软删记录 "
        "POST /portal/quote/whitelist/queryList"
    )
    def test_查询白名单不返回软删记录(
        self,
        quote_whitelist_interface: WhitelistInterface,
        query_soft_deleted_row,
        query_db_guard,
    ) -> None:
        area_id, item_no = query_soft_deleted_row

        data = _assert_query_success(
            quote_whitelist_interface.query_list(
                area_id=area_id,
                item_no=item_no,
                page_no=1,
                page_size=10,
            ),
            0,
            1,
            10,
        )
        assert data["list"] == []

    @allure.title(
        "生鲜厂商报价系统·查询白名单非法区域 "
        "POST /portal/quote/whitelist/queryList"
    )
    @pytest.mark.parametrize("area_id", ["999", "0", "-1", ""])
    def test_查询白名单非法区域(
        self,
        area_id: str,
        quote_whitelist_interface: WhitelistInterface,
        query_db_guard,
    ) -> None:
        data = _assert_query_success(
            _request(
                quote_whitelist_interface,
                {"areaId": area_id, "pageNo": 1, "pageSize": 10},
            ),
            0,
            1,
            10,
        )
        assert data["list"] == []

    @allure.title(
        "生鲜厂商报价系统·查询白名单分页参数校验 "
        "POST /portal/quote/whitelist/queryList"
    )
    @pytest.mark.parametrize(
        ("page_no", "page_size", "expected_no", "expected_size", "expected_len"),
        [
            (0, 10, 0, 10, 0),
            (-1, 10, -1, 10, 0),
            (1.5, 10, 1, 10, 10),
            ("1", 10, 1, 10, 10),
            (1, 0, 1, 0, 0),
            (1, -1, 1, -1, 0),
            (1, 10000, 1, 10000, None),
        ],
    )
    def test_查询白名单分页参数校验(
        self,
        page_no,
        page_size,
        expected_no: int,
        expected_size: int,
        expected_len: int | None,
        quote_whitelist_interface: WhitelistInterface,
        query_paged_area,
        query_db_guard,
    ) -> None:
        area_id, db_total = query_paged_area

        data = _assert_query_success(
            _request(
                quote_whitelist_interface,
                {"areaId": area_id, "pageNo": page_no, "pageSize": page_size},
            ),
            db_total,
            expected_no,
            expected_size,
        )
        if expected_len is None:
            assert len(data["list"]) == db_total
        else:
            assert len(data["list"]) == min(expected_len, db_total)

    @allure.title(
        "生鲜厂商报价系统·查询白名单请求体非对象 "
        "POST /portal/quote/whitelist/queryList"
    )
    @pytest.mark.parametrize(
        ("name", "payload", "raw_body"),
        [
            ("no_body", None, None),
            ("null_body", None, "null"),
            ("array_body", [], None),
            ("string_body", "abc", None),
            ("number_body", 123, None),
        ],
    )
    def test_查询白名单请求体非对象(
        self,
        name: str,
        payload,
        raw_body,
        quote_whitelist_interface: WhitelistInterface,
        query_db_guard,
    ) -> None:
        response = _request(quote_whitelist_interface, payload, raw_body)
        assert response.status_code == 400, f"{name}: {response.text}"
        ApiAssert.response_time(response, 3000)
        assert response.json().get("status") == 400

    @allure.title(
        "生鲜厂商报价系统·查询白名单额外字段 "
        "POST /portal/quote/whitelist/queryList"
    )
    def test_查询白名单额外字段(
        self,
        quote_whitelist_interface: WhitelistInterface,
        query_paged_area,
        query_db_guard,
    ) -> None:
        area_id, db_total = query_paged_area

        data = _assert_query_success(
            _request(
                quote_whitelist_interface,
                {
                    "areaId": area_id,
                    "pageNo": 1,
                    "pageSize": 10,
                    "fakeField": "fakeValue",
                },
            ),
            db_total,
            1,
            10,
        )
        assert len(data["list"]) == min(10, db_total)

    @allure.title(
        "生鲜厂商报价系统·查询白名单货号为空 "
        "POST /portal/quote/whitelist/queryList"
    )
    @pytest.mark.parametrize("item_no", ["", "   "])
    def test_查询白名单货号为空(
        self,
        item_no: str,
        quote_whitelist_interface: WhitelistInterface,
        query_paged_area,
        query_db_guard,
    ) -> None:
        area_id, db_total = query_paged_area

        data = _assert_query_success(
            _request(
                quote_whitelist_interface,
                {
                    "areaId": area_id,
                    "itemNo": item_no,
                    "pageNo": 1,
                    "pageSize": 10,
                },
            ),
            db_total,
            1,
            10,
        )
        assert len(data["list"]) == min(10, db_total)

    @allure.title(
        "生鲜厂商报价系统·查询白名单货号类型 "
        "POST /portal/quote/whitelist/queryList"
    )
    def test_查询白名单货号类型(
        self,
        quote_whitelist_interface: WhitelistInterface,
        query_active_row,
        query_db_guard,
    ) -> None:
        area_id, item_no = query_active_row

        # 数字类型会被接受
        int_data = _assert_query_success(
            _request(
                quote_whitelist_interface,
                {
                    "areaId": area_id,
                    "itemNo": int(item_no),
                    "pageNo": 1,
                    "pageSize": 10,
                },
            ),
            1,
            1,
            10,
        )
        assert str(int_data["list"][0]["itemNo"]) == item_no

    @allure.title(
        "生鲜厂商报价系统·查询白名单 SQL 注入 "
        "POST /portal/quote/whitelist/queryList"
    )
    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("itemNo", "4143235' OR '1'='1"),
            ("areaId", "1 OR 1=1"),
        ],
    )
    def test_查询白名单SQL注入(
        self,
        field: str,
        value: str,
        quote_whitelist_interface: WhitelistInterface,
        query_db_guard,
    ) -> None:
        payload = {"areaId": "1", "pageNo": 1, "pageSize": 10, field: value}

        data = _assert_query_success(
            _request(quote_whitelist_interface, payload),
            0,
            1,
            10,
        )
        assert data["list"] == []

    @allure.title(
        "生鲜厂商报价系统·未登录查询白名单 "
        "POST /portal/quote/whitelist/queryList"
    )
    def test_未登录查询白名单(
        self,
        quote_whitelist_unauth_client,
        query_db_guard,
    ) -> None:
        response = quote_whitelist_unauth_client.request(
            "POST",
            QUERY_PATH,
            payload={"areaId": "1", "pageNo": 1, "pageSize": 10},
        )
        assert response.status_code in {200, 401, 403}, response.text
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
