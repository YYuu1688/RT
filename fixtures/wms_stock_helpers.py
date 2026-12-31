"""WMS 库存查询与流程前置条件校验辅助。"""

from __future__ import annotations

import math
from datetime import date, timedelta
from typing import Any

from core.assertion import ApiAssert
from core.db_client import DBClient
from core.performance import ApiCategory, assert_response_time_from_response
from interface.pc.wms.stock_interface import StockInterface

# base_area.function_type 库区功能类型：1 存储区 / 2 分拣区 / 3 暂存区
PICKING_FUNCTION_TYPE = 2
STOCK_PAGE_SIZE = 100
# 库存不足时默认通过库存调整接口增加的库存数量
STOCK_ADJUST_QTY = 100


def _parse_exp_date(value: Any) -> date | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def _fetch_picking_area_ids(
    db_client: DBClient,
    dc_code: str | None = None,
) -> set[int]:
    """按 base_area.function_type=2 取分拣区 id 集合（不是看 area_name）。"""
    sql = (
        "SELECT id FROM base_area "
        "WHERE function_type = %s AND deleted = 0 AND status = 1"
    )
    params: list[Any] = [PICKING_FUNCTION_TYPE]
    if dc_code:
        sql += " AND dc_code = %s"
        params.append(str(dc_code))
    rows = db_client.fetch_all(sql, tuple(params))
    return {int(row["id"]) for row in rows}


def query_stock_records(
    stock_interface: StockInterface,
    goods_code: str,
    *,
    page_size: int = STOCK_PAGE_SIZE,
) -> list[dict[str, Any]]:
    """分页查询商品全部库存记录。"""
    records: list[dict[str, Any]] = []
    page = 1
    while True:
        payload = {
            "whseId": "",
            "areaId": "",
            "locationCode": "",
            "goodsCode": goods_code,
            "goodsName": "",
            "supplierCode": "",
            "supplierName": "",
            "tempLayer": "",
            "goodsClass": "",
            "expireStatus": "",
            "stockStatus": "",
            "warnDaysOperator": "",
            "warnDays": "",
            "pageSize": page_size,
            "currentPage": page,
        }
        response = stock_interface.get_stock_data(payload)
        ApiAssert.status_code(response, 200)
        assert_response_time_from_response(response, ApiCategory.READ_LIST)
        ApiAssert.business_code(response)
        ApiAssert.business_msg(response)

        data = response.json().get("data") or {}
        page_records = data.get("records") or []
        records.extend(page_records)
        total_pages = int(data.get("totalPages") or 1)
        if page >= total_pages or not page_records:
            break
        page += 1
    return records


def _query_picking_stock_state(
    stock_interface: StockInterface,
    db_client: DBClient,
    goods_code: str,
    *,
    dc_code: str | None = None,
    min_available_qty: float = 1.0,
) -> dict[str, Any]:
    """查询商品库存并按分拣区、效期、可用库存三层过滤。"""
    tomorrow = date.today() + timedelta(days=1)
    picking_area_ids = _fetch_picking_area_ids(db_client, dc_code)
    assert picking_area_ids, (
        f"base_area 未找到分拣区（function_type={PICKING_FUNCTION_TYPE}）："
        f"dc_code={dc_code}"
    )
    records = query_stock_records(stock_interface, goods_code)
    picking_records = [
        row
        for row in records
        if int(row.get("areaId") or 0) in picking_area_ids
    ]
    future_records = [
        row
        for row in picking_records
        if (_parse_exp_date(row.get("expDate")) or date.min) > tomorrow
    ]
    available_records = [
        row
        for row in future_records
        if float(row.get("availableQty") or 0) > min_available_qty
    ]
    return {
        "tomorrow": tomorrow,
        "picking_area_ids": picking_area_ids,
        "records": records,
        "picking_records": picking_records,
        "future_records": future_records,
        "available_records": available_records,
    }


def _stock_state_message(
    goods_code: str,
    state: dict[str, Any],
    min_available_qty: float,
) -> str:
    return (
        f"商品 {goods_code} 库存不满足流程前置条件："
        f"库存记录 {len(state['records'])} 条，"
        f"分拣区(areaId={sorted(state['picking_area_ids'])}) "
        f"{len(state['picking_records'])} 条，"
        f"效期>{state['tomorrow']} {len(state['future_records'])} 条，"
        f"可用库存>{min_available_qty} "
        f"{len(state['available_records'])} 条"
    )


def assert_picking_stock_sufficient(
    stock_interface: StockInterface,
    db_client: DBClient,
    goods_code: str,
    *,
    dc_code: str | None = None,
    min_available_qty: float = 1.0,
) -> list[dict[str, Any]]:
    """校验商品在分拣区存在效期晚于明天且可用库存大于指定值的记录。"""
    state = _query_picking_stock_state(
        stock_interface,
        db_client,
        goods_code,
        dc_code=dc_code,
        min_available_qty=min_available_qty,
    )
    assert state["available_records"], _stock_state_message(
        goods_code,
        state,
        min_available_qty,
    )
    return state["available_records"]


def _spec_pack_factor(goods_spec: Any) -> int:
    """按规格（如 1*2*2）推算箱规数量，用于换算 adjustPackQty。"""
    parts = [
        int(part)
        for part in str(goods_spec or "").split("*")
        if part.strip().isdigit()
    ]
    factor = math.prod(parts) if parts else 1
    return factor if factor > 0 else 1


def build_adjust_create_payload(
    stock_record: dict[str, Any],
    *,
    adjust_qty: int = STOCK_ADJUST_QTY,
) -> dict[str, Any]:
    """按库存记录动态构造库存调整（增加）入参。"""
    factor = _spec_pack_factor(stock_record.get("goodsSpec"))
    adjust_pack_qty = round(adjust_qty / factor)
    item = {
        "stockId": int(stock_record["id"]),
        "locationCode": stock_record.get("locationCode") or "",
        "whseId": int(stock_record.get("whseId") or 0),
        "whseName": stock_record.get("whseName") or "",
        "areaId": int(stock_record.get("areaId") or 0),
        "areaName": stock_record.get("areaName") or "",
        "containerCode": stock_record.get("containerCode") or "",
        "innerContainerCode": stock_record.get("innerContainerCode") or "",
        "goodsCode": stock_record.get("goodsCode") or "",
        "goodsName": stock_record.get("goodsName") or "",
        "goodsSpec": stock_record.get("goodsSpec") or "",
        "goodsUnit": stock_record.get("goodsUnit") or "",
        "uom": int(stock_record.get("uom") or 1),
        "supplierCode": stock_record.get("supplierCode") or "",
        "supplierName": stock_record.get("supplierName") or "",
        "batchNo": stock_record.get("batchNo") or "",
        "batchId": int(stock_record.get("batchId") or 0),
        "mfgDate": stock_record.get("mfgDate") or "",
        "expDate": stock_record.get("expDate") or "",
        "ownerCode": stock_record.get("ownerCode") or "",
        "ownerName": stock_record.get("ownerName") or "",
        "adjustQty": adjust_qty,
        "adjustPackQty": adjust_pack_qty,
    }
    return {
        "adjustType": 1,
        "adjustDirection": 1,
        "adjustReason": "",
        "items": [item],
    }


def ensure_picking_stock_sufficient(
    stock_interface: StockInterface,
    db_client: DBClient,
    goods_code: str,
    *,
    dc_code: str | None = None,
    min_available_qty: float = 1.0,
    adjust_qty: int = STOCK_ADJUST_QTY,
) -> list[dict[str, Any]]:
    """确保商品在分拣区库存充足；不足时调用库存调整接口增加库存后重查。"""
    state = _query_picking_stock_state(
        stock_interface,
        db_client,
        goods_code,
        dc_code=dc_code,
        min_available_qty=min_available_qty,
    )
    if state["available_records"]:
        return state["available_records"]

    # 只能对分拣区且效期晚于明天的库存记录加库存；优先单箱规格（uom=1）
    candidates = state["future_records"]
    assert candidates, (
        f"{_stock_state_message(goods_code, state, min_available_qty)}；"
        "无分拣区且效期晚于明天的库存记录可供调整"
    )
    target = max(
        candidates,
        key=lambda row: (
            int(row.get("uom") or 0) == 1,
            float(row.get("availableQty") or 0),
            int(row.get("id") or 0),
        ),
    )
    payload = build_adjust_create_payload(target, adjust_qty=adjust_qty)
    response = stock_interface.adjust_create(payload)
    ApiAssert.status_code(response, 200)
    assert_response_time_from_response(response, ApiCategory.WRITE_CREATE)
    ApiAssert.business_code(response)
    ApiAssert.business_msg(response)

    refreshed = _query_picking_stock_state(
        stock_interface,
        db_client,
        goods_code,
        dc_code=dc_code,
        min_available_qty=min_available_qty,
    )
    assert refreshed["available_records"], (
        f"调用库存调整接口增加 {adjust_qty} 后仍不满足前置条件："
        f"{_stock_state_message(goods_code, refreshed, min_available_qty)}"
    )
    return refreshed["available_records"]
