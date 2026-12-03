"""生鲜厂商报价系统 - 模块共享 fixture。

鉴权、接口对象、数据库客户端等通用 fixture 继承自 ``cases/conftest.py``；
这里只放本模块的测试数据构造和写库清理。
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from core.request_client import RequestClient, RetryConfig
from fixtures.api_helpers import is_enabled
from fixtures.quote_assertions import QuoteAssert
from fixtures.quote_db_helpers import fetch_whitelist_rows_by_items
from interface.pc.fresh_produce_supplier_quotation.whitelist_interface import (
    WhitelistInterface,
)

IMPORT_FILE = Path("data/pc/fresh_produce_supplier_quotation/whitelist_import.xlsx")

# 删除、流程用例共用的目标数据：华东（area_id=1）+ 3505095
WHITELIST_TARGET_AREA_ID = "1"
WHITELIST_TARGET_ITEM_NO = "3505095"
WHITELIST_SINGLE_IMPORT_FILE = Path(
    "data/pc/fresh_produce_supplier_quotation/whitelist_flow_import.xlsx"
)

# 取值来自 whitelist_import.xlsx 的预览结果，结构对齐
# contracts/pc/fresh_produce_supplier_quotation.json 的
# pc.quote.whitelist.import_confirm。单接口用例不调用 importPreview，
# 因此这里写显式入参。
IMPORT_CONFIRM_PAYLOAD: list[dict[str, Any]] = [
    {
        "lineNo": 2,
        "areaId": "2",
        "areaName": "华北",
        "itemNo": "141285",
        "verStatus": 1,
        "verResult": "通过, 待导入",
    },
    {
        "lineNo": 3,
        "areaId": "2",
        "areaName": "华北",
        "itemNo": "1923803",
        "verStatus": 1,
        "verResult": "通过, 待导入",
    },
    {
        "lineNo": 4,
        "areaId": "2",
        "areaName": "华北",
        "itemNo": "12780",
        "verStatus": 1,
        "verResult": "通过, 待导入",
    },
]


def _query_active_whitelist_items(
    interface: WhitelistInterface,
    target: dict[str, str],
) -> list[dict[str, Any]]:
    """查询目标区域 + 货号的当前启用记录。"""
    response = interface.query_list(
        area_id=target["area_id"],
        item_no=target["item_no"],
        page_no=1,
        page_size=100,
    )
    body = QuoteAssert.success(response)
    return body["body"]["list"]


def _ensure_whitelist_exists(
    interface: WhitelistInterface,
    target: dict[str, str],
    import_file: Path,
) -> None:
    """缺失时通过导入补齐目标记录；造数不计入用例断言。"""
    if _query_active_whitelist_items(interface, target):
        return

    preview_response = interface.import_preview(import_file)
    preview_items = QuoteAssert.import_preview(preview_response, expected_total=1)
    confirm_response = interface.import_confirm(preview_items)
    QuoteAssert.success(confirm_response)


@pytest.fixture
def whitelist_import_file() -> Path:
    """白名单导入前置文件。"""
    return IMPORT_FILE


@pytest.fixture
def import_confirm_payload() -> list[dict[str, Any]]:
    """importConfirm 显式入参；每个用例拿到独立副本。"""
    return [dict(item) for item in IMPORT_CONFIRM_PAYLOAD]


@pytest.fixture
def import_confirm_enabled(project_config) -> None:
    """写库开关未打开时跳过用例，避免普通回归误写库。"""
    if not is_enabled(
        project_config.get("write_api.import_confirm.enabled", False)
    ):
        pytest.skip("未启用 write_api.import_confirm.enabled，跳过写库用例")


@pytest.fixture
def whitelist_target() -> dict[str, str]:
    """删除、流程用例共用的固定区域 + 货号。"""
    return {
        "area_id": WHITELIST_TARGET_AREA_ID,
        "item_no": WHITELIST_TARGET_ITEM_NO,
    }


@pytest.fixture
def whitelist_single_import_file() -> Path:
    """单行导入文件，只含目标区域 + 货号。"""
    return WHITELIST_SINGLE_IMPORT_FILE


@pytest.fixture
def whitelist_flow_enabled(project_config) -> None:
    """写库流程默认关闭，避免普通回归误删、误写环境数据。"""
    if not is_enabled(
        project_config.get("write_api.whitelist_flow.enabled", False)
    ):
        pytest.skip("未启用 write_api.whitelist_flow.enabled，跳过流程用例")


@pytest.fixture
def flow_record_id(
    whitelist_flow_enabled,
    quote_whitelist_interface: WhitelistInterface,
    whitelist_target: dict[str, str],
    whitelist_single_import_file: Path,
) -> int:
    """流程第一步：确保起点有数据（没有就导入造数），并返回记录 id。"""
    _ensure_whitelist_exists(
        quote_whitelist_interface,
        whitelist_target,
        whitelist_single_import_file,
    )
    items = _query_active_whitelist_items(
        quote_whitelist_interface,
        whitelist_target,
    )
    assert items, (
        f"流程起点造数失败：areaId={whitelist_target['area_id']}，"
        f"itemNo={whitelist_target['item_no']}"
    )
    return items[0]["id"]


@pytest.fixture
def quote_whitelist_unauth_client(project_config) -> RequestClient:
    """无鉴权客户端：只带模块 base_url 和公共头，不带 Authorization/Cookie。"""
    pc_cfg = project_config.get_env("pc", {}) or {}
    module_cfg = project_config.get_env(
        "pc.modules.fresh_produce_supplier_quotation",
        {},
    ) or {}
    base_url = str(module_cfg.get("base_url") or "").strip()
    if not base_url:
        pytest.skip("未配置模块 base_url，跳过无鉴权用例")

    headers: dict[str, str] = {}
    for source in (pc_cfg.get("headers") or {}, module_cfg.get("headers") or {}):
        headers.update({str(key): str(value) for key, value in source.items()})

    return RequestClient(
        base_url=base_url,
        default_headers=headers,
        timeout=float(pc_cfg.get("timeout", 10) or 10),
        retry_config=RetryConfig(total=0, status_codes=set()),
    )


@pytest.fixture
def whitelist_delete_case(
    quote_whitelist_interface: WhitelistInterface,
    whitelist_target: dict[str, str],
    whitelist_single_import_file: Path,
) -> int:
    """删除单接口用例：前置确保有数据，结束后恢复为启用状态。"""
    _ensure_whitelist_exists(
        quote_whitelist_interface,
        whitelist_target,
        whitelist_single_import_file,
    )
    items = _query_active_whitelist_items(
        quote_whitelist_interface,
        whitelist_target,
    )
    assert items, (
        f"删除用例前置失败：目标数据不存在，"
        f"areaId={whitelist_target['area_id']}，"
        f"itemNo={whitelist_target['item_no']}"
    )

    yield items[0]["id"]

    # 删除是软删，用例结束后重新导入恢复，避免影响后续用例
    _ensure_whitelist_exists(
        quote_whitelist_interface,
        whitelist_target,
        whitelist_single_import_file,
    )


@pytest.fixture
def cross_area_whitelist_pair(
    module_db_client,
) -> Iterator[dict[str, Any]]:
    """找一组跨区域同货号的启用记录，结束后恢复被删除的一条。

    区域+货号唯一，但同一货号可以在不同区域各有一条记录，用来验证删除隔离性。
    """
    db = module_db_client("fresh_produce_supplier_quotation")
    rows = db.fetch_all(
        "SELECT w.id, w.area_id, w.item_no "
        "FROM non_win_item_whitelist w "
        "JOIN (SELECT item_no FROM non_win_item_whitelist "
        "      WHERE status = 1 GROUP BY item_no "
        "      HAVING COUNT(DISTINCT area_id) >= 2) t "
        "ON t.item_no = w.item_no "
        "WHERE w.status = 1 ORDER BY w.item_no, w.area_id"
    )

    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        grouped.setdefault(str(row["item_no"]), []).append(row)

    for item_no, group in grouped.items():
        if len({str(row["area_id"]) for row in group}) < 2:
            continue
        first = group[0]
        other = next(
            row for row in group if str(row["area_id"]) != str(first["area_id"])
        )
        yield {
            "item_no": item_no,
            "delete_area_id": str(first["area_id"]),
            "delete_id": first["id"],
            "keep_area_id": str(other["area_id"]),
            "keep_id": other["id"],
        }
        # 删除是软删，结束后把被删的一条恢复为启用
        db.execute(
            "UPDATE non_win_item_whitelist SET status = 1 WHERE id = %s",
            (first["id"],),
        )
        return

    pytest.skip("环境中没有跨区域同货号的启用记录")


@pytest.fixture
def import_confirm_existing_ids(
    import_confirm_enabled,
    module_db_client,
    project_config,
    import_confirm_payload: list[dict[str, Any]],
) -> set[int]:
    """记录导入前已存在的白名单 id，并在用例结束后删除本次新增行。"""
    db = module_db_client("fresh_produce_supplier_quotation")
    existing_ids = {
        row["id"]
        for row in fetch_whitelist_rows_by_items(db, import_confirm_payload)
    }

    yield existing_ids

    if not is_enabled(
        project_config.get("write_api.import_confirm.cleanup", True)
    ):
        return
    for row in fetch_whitelist_rows_by_items(db, import_confirm_payload):
        if row["id"] not in existing_ids:
            db.execute(
                "DELETE FROM non_win_item_whitelist WHERE id=%s",
                (row["id"],),
            )
