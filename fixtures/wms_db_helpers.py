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
        "goods_class, goods_unit, require_qty, plan_qty "
        "FROM ob_order_detail WHERE order_no = %s AND is_deleted = 0 "
        "ORDER BY id",
        (str(order_no),),
    )
    return (main_rows[0] if main_rows else None), list(detail_rows)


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
