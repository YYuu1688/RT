"""生鲜厂商报价系统 - 数据库校验辅助。"""

from __future__ import annotations

from typing import Any

from core.db_client import DBClient

WHITELIST_TABLE = "non_win_item_whitelist"

# 删除接口是软删：接口返回后记录仍在，status 由 1 变为 9（2026-11-27 实测）。
WHITELIST_DELETED_STATUS = 9


def _whitelist_where(
    area_id: str,
    item_no: str | None = None,
) -> tuple[str, tuple[Any, ...]]:
    """白名单查询条件：区域 + 启用状态，可选商品编码。"""
    clauses = ["area_id = %s", "status = 1"]
    params: list[Any] = [str(area_id)]
    if item_no:
        clauses.append("item_no = %s")
        params.append(str(item_no))
    return " AND ".join(clauses), tuple(params)


def count_whitelist(
    db_client: DBClient,
    *,
    area_id: str,
    item_no: str | None = None,
) -> int:
    """统计白名单总数；传 item_no 时统计精准搜索结果。"""
    where, params = _whitelist_where(area_id, item_no)
    value = db_client.fetch_value(
        f"SELECT COUNT(*) FROM non_win_item_whitelist WHERE {where}",
        params,
    )
    return int(value or 0)


def fetch_whitelist_page(
    db_client: DBClient,
    *,
    area_id: str,
    page_no: int,
    page_size: int,
    item_no: str | None = None,
) -> list[dict[str, Any]]:
    """按 id 升序查询白名单分页；传 item_no 时查询精准搜索结果。"""
    where, params = _whitelist_where(area_id, item_no)
    offset = (page_no - 1) * page_size
    return db_client.fetch_all(
        "SELECT id, area_id, item_no, item_name, "
        "category_code, category_name, line_code, line_name "
        f"FROM non_win_item_whitelist WHERE {where} "
        "ORDER BY id ASC LIMIT %s OFFSET %s",
        (*params, page_size, offset),
    )


def fetch_whitelist_by_item(
    db_client: DBClient,
    *,
    area_id: str,
    item_no: str,
) -> list[dict[str, Any]]:
    """按区域 + 货号查询，不限制状态，用于导入前后校验。"""
    return db_client.fetch_all(
        "SELECT id, area_id, item_no, item_name, category_code, category_name, "
        "line_code, line_name, status FROM non_win_item_whitelist "
        "WHERE area_id = %s AND item_no = %s",
        (str(area_id), str(item_no)),
    )


def count_active_whitelist(db_client: DBClient) -> int:
    """统计整张白名单表的启用记录数（不区分区域）。"""
    value = db_client.fetch_value(
        "SELECT COUNT(*) FROM non_win_item_whitelist WHERE status = 1"
    )
    return int(value or 0)


def count_active_whitelist_by_area(
    db_client: DBClient,
    *,
    area_id: str,
) -> int:
    """统计指定区域的启用记录数。"""
    value = db_client.fetch_value(
        "SELECT COUNT(*) FROM non_win_item_whitelist "
        "WHERE area_id = %s AND status = 1",
        (str(area_id),),
    )
    return int(value or 0)


def fetch_whitelist_row_by_id(
    db_client: DBClient,
    record_id: int,
) -> dict[str, Any] | None:
    """按 id 查询白名单记录，带审计时间，用于删除前后对比。"""
    rows = db_client.fetch_all(
        "SELECT id, area_id, item_no, status, create_time, update_time "
        "FROM non_win_item_whitelist WHERE id = %s",
        (int(record_id),),
    )
    return rows[0] if rows else None


def fetch_latest_whitelist_by_item(
    db_client: DBClient,
    *,
    area_id: str,
    item_no: str,
) -> dict[str, Any] | None:
    """按区域 + 货号取最新一条白名单，并一次带出商品主数据字段。

    流程用例要求 DB 兜底只查 1 次，因此把 `items` 的名称/分类/条线
    一起 join 出来，避免再单独查商品主数据。
    """
    rows = db_client.fetch_all(
        "SELECT w.id, w.area_id, w.item_no, w.item_name, w.category_code, "
        "w.category_name, w.line_code, w.line_name, w.status, "
        "i.item_name AS master_item_name, "
        "i.category_code AS master_category_code, "
        "i.category_name AS master_category_name, "
        "i.line_code AS master_line_code, "
        "i.line_name AS master_line_name "
        "FROM non_win_item_whitelist w "
        "LEFT JOIN items i ON i.area_id = w.area_id AND i.item_no = w.item_no "
        "WHERE w.area_id = %s AND w.item_no = %s "
        "ORDER BY w.update_time DESC, w.id DESC LIMIT 1",
        (str(area_id), str(item_no)),
    )
    return rows[0] if rows else None


def fetch_whitelist_rows_by_items(
    db_client: DBClient,
    items: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """按一组预览项批量查询白名单，不限制状态。"""
    rows: list[dict[str, Any]] = []
    for item in items:
        rows.extend(
            fetch_whitelist_by_item(
                db_client,
                area_id=str(item["areaId"]),
                item_no=str(item["itemNo"]),
            )
        )
    return rows


def fetch_item_master(
    db_client: DBClient,
    *,
    area_id: str,
    item_no: str,
) -> dict[str, Any]:
    """查询商品主数据；导入确认后白名单的名称/分类/条线应与之保持一致。"""
    rows = db_client.fetch_all(
        "SELECT item_name, category_code, category_name, line_code, line_name "
        "FROM items WHERE area_id = %s AND item_no = %s",
        (str(area_id), str(item_no)),
    )
    assert len(rows) == 1, (
        f"商品主数据应唯一：area_id={area_id}，item_no={item_no}，"
        f"实际 {len(rows)} 行"
    )
    return rows[0]


def join_code_name(code: Any, name: Any) -> str:
    """接口把分类/条线拼成 "code-name"。"""
    code_text = str(code or "").strip()
    name_text = str(name or "").strip()
    if code_text and name_text:
        return f"{code_text}-{name_text}"
    return name_text or code_text


def name_part(value: Any) -> str:
    """取 "code-name" 里的名称部分。"""
    text = str(value or "").strip()
    if "-" in text:
        return text.split("-", 1)[1].strip()
    return text


def assert_whitelist_matches(
    api_items: list[dict[str, Any]],
    db_rows: list[dict[str, Any]],
) -> None:
    """逐条比对接口白名单与数据库记录。"""
    assert len(api_items) == len(db_rows), (
        f"白名单数量不一致：接口 {len(api_items)}，数据库 {len(db_rows)}"
    )

    for index, (api_item, db_row) in enumerate(zip(api_items, db_rows)):
        assert api_item["id"] == db_row["id"], (
            f"第 {index} 条 id 不一致：接口 {api_item['id']}，数据库 {db_row['id']}"
        )
        assert api_item["areaId"] == db_row["area_id"], (
            f"第 {index} 条 areaId 不一致：接口 {api_item['areaId']}，"
            f"数据库 {db_row['area_id']}"
        )
        assert api_item["itemNo"] == db_row["item_no"], (
            f"第 {index} 条 itemNo 不一致：接口 {api_item['itemNo']}，"
            f"数据库 {db_row['item_no']}"
        )
        assert api_item["itemName"] == db_row["item_name"], (
            f"第 {index} 条 itemName 不一致：接口 {api_item['itemName']}，"
            f"数据库 {db_row['item_name']}"
        )
        # 接口的 category_code 可能经过映射，和 whitelist 表的 category_code
        # 不一定相同（例如 DC... 映射为 1993...），因此只比对名称部分。
        assert name_part(api_item["categoryName"]) == str(
            db_row["category_name"]
        ), (
            f"第 {index} 条 categoryName 名称不一致：接口 {api_item['categoryName']}，"
            f"数据库 {db_row['category_name']}"
        )
        assert api_item["lineName"] == join_code_name(
            db_row["line_code"], db_row["line_name"]
        ), (
            f"第 {index} 条 lineName 不一致：接口 {api_item['lineName']}"
        )
        # areaName 在数据库中无对应字段，暂不比对
