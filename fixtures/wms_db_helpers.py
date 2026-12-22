"""WMS 项目数据库校验辅助。"""

from __future__ import annotations

import time
from typing import Any

import pytest
from loguru import logger

from core.db_client import DBClient


def fetch_goods_master(db_client: DBClient, goods_code: str) -> dict[str, Any]:
    """查询商品主数据和规格（base_goods + base_goods_spec）。"""
    goods_rows = db_client.fetch_all(
        "SELECT goods_code, goods_name, temp_layer, goods_class, receive_unit "
        "FROM base_goods WHERE goods_code = %s AND deleted = 0 LIMIT 1",
        (str(goods_code),),
    )
    assert len(goods_rows) == 1, (
        f"base_goods 应查到 1 条：goods_code={goods_code}，"
        f"实际 {len(goods_rows)} 条"
    )
    spec_rows = db_client.fetch_all(
        "SELECT pack_spec, pack_num, measurement_unit, is_du "
        "FROM base_goods_spec WHERE goods_code = %s AND deleted = 0 ORDER BY id",
        (str(goods_code),),
    )
    goods = dict(goods_rows[0])
    goods["specs"] = list(spec_rows)
    return goods


def fetch_outbound_order(
    db_client: DBClient,
    order_no: str,
) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    """按订单号查出库订单主表和明细表。"""
    main_rows = db_client.fetch_all(
        "SELECT dc_code, order_no, store_code, owner_code, work_mode, "
        "delivery_date, expiry_date, status, remark "
        "FROM ob_order_main WHERE order_no = %s AND is_deleted = 0 LIMIT 1",
        (str(order_no),),
    )
    detail_rows = db_client.fetch_all(
        "SELECT goods_code, goods_name, goods_spec, measure_unit, temp_layer, "
        "goods_class, goods_unit, require_qty, plan_qty, alloc_status, "
        "allocated_qty, short_qty "
        "FROM ob_order_detail WHERE order_no = %s AND is_deleted = 0 "
        "ORDER BY id",
        (str(order_no),),
    )
    return (main_rows[0] if main_rows else None), list(detail_rows)


def fetch_outbound_reservations(
    db_client: DBClient,
    order_no: str,
    goods_code: str | None = None,
) -> list[dict[str, Any]]:
    """查询订单预占库存记录（ob_order_detail_reserve）。

    同一订单命中多个库存点时可能存在多条预占记录，调用方不要断言条数。
    """
    sql = (
        "SELECT goods_code, stock_id, location_code, reserve_qty, "
        "reserve_status "
        "FROM ob_order_detail_reserve "
        "WHERE order_no = %s AND is_deleted = 0"
    )
    params: list[Any] = [str(order_no)]
    if goods_code:
        sql += " AND goods_code = %s"
        params.append(str(goods_code))
    sql += " ORDER BY id"
    return db_client.fetch_all(sql, tuple(params))


def wait_outbound_order_allocated(
    db_client: DBClient,
    order_no: str,
    *,
    timeout_seconds: int = 120,
    interval_seconds: int = 3,
) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    """轮询出库订单预占库存结果：主表 status=3 或 4 且明细 alloc_status=3。

    - 查到 status=6：直接 pytest.skip，并在原因中标明订单号
    - 预占完成：返回 (主表记录, 明细列表)
    - 超时：返回最后一次查询结果，由用例断言失败给出实际状态
    """
    deadline = time.monotonic() + timeout_seconds
    main: dict[str, Any] | None = None
    details: list[dict[str, Any]] = []
    last_status = -1
    last_alloc_status = -1

    while True:
        main, details = fetch_outbound_order(db_client, order_no)
        if main is not None:
            last_status = int(main["status"])
            if last_status == 6:
                message = f"订单 {order_no} status=6，跳过预占库存校验"
                logger.warning(message)
                pytest.skip(message)
            if details:
                last_alloc_status = int(details[0]["alloc_status"])
                if last_status in (3, 4) and last_alloc_status == 3:
                    logger.info(
                        "订单 {} 预占库存完成：status={}，alloc_status={}",
                        order_no,
                        last_status,
                        last_alloc_status,
                    )
                    return main, details

        if time.monotonic() >= deadline:
            logger.warning(
                "等待订单 {} 预占库存超时：status={}，alloc_status={}",
                order_no,
                last_status,
                last_alloc_status,
            )
            return main, details

        time.sleep(interval_seconds)


def wait_outbound_order_source_no(
    db_client: DBClient,
    order_no: str,
    *,
    timeout_seconds: int = 300,
    interval_seconds: int = 15,
) -> tuple[int, str]:
    """轮询出库订单的 source_no，总时长 5 分钟，每 15 秒查一次。

    - 查到 status=6：直接 pytest.skip，并在 skip 原因中标明订单号和状态
    - source_no 有值：返回 (status, source_no)
    - 超时：返回最后一次 (status, source_no)，source_no 可能为空
    """
    deadline = time.monotonic() + timeout_seconds
    last_status = -1
    last_source_no = ""

    while True:
        rows = db_client.fetch_all(
            "SELECT status, source_no FROM ob_order_main "
            "WHERE order_no = %s AND is_deleted = 0 LIMIT 1",
            (str(order_no),),
        )
        if rows:
            last_status = int(rows[0]["status"])
            last_source_no = str(rows[0]["source_no"] or "").strip()
            if last_status == 6:
                message = (
                    f"订单 {order_no} status=6，跳过 source_no 校验"
                )
                logger.warning(message)
                pytest.skip(message)
            if last_source_no:
                return last_status, last_source_no

        if time.monotonic() >= deadline:
            logger.warning(
                "等待订单 {} source_no 超时：status={}，source_no={!r}",
                order_no,
                last_status,
                last_source_no,
            )
            return last_status, last_source_no

        time.sleep(interval_seconds)
