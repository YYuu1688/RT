"""DC 数据库校验辅助。

当前表名与列名按以下假设编写，实际库不一致时只需要改本文件：
- 表名：dc_info
- 主键：id
- 列名：snake_case，接口字段：camelCase
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from core.db_client import DBClient

DC_TABLE = "dc_info"

# 数据库列名 -> 接口字段名
DC_COLUMN_FIELDS: dict[str, str] = {
    "id": "id",
    "dc_code": "dcCode",
    "dc_name": "dcName",
    "dc_type": "dcType",
    "storage_env": "storageEnv",
    "city": "city",
    "warehouse_area": "warehouseArea",
    "status": "status",
    "contact_person": "contactPerson",
    "contact_phone1": "contactPhone1",
    "description": "description",
    "address": "address",
}


def fetch_dc_by_id(db_client: DBClient, dc_id: int) -> dict[str, Any] | None:
    """按主键查询 DC 记录。"""
    return db_client.fetch_one(
        f"SELECT * FROM {DC_TABLE} WHERE id = %s",
        (dc_id,),
    )


def fetch_dc_by_code(db_client: DBClient, dc_code: str) -> dict[str, Any] | None:
    """按业务编码查询 DC 记录。"""
    return db_client.fetch_one(
        f"SELECT * FROM {DC_TABLE} WHERE dc_code = %s",
        (dc_code,),
    )


def normalize_db_value(value: Any) -> Any:
    """把数据库类型归一化到便于和接口比较的形式。"""
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, bool):
        return int(value)
    return value


def assert_dc_row_matches(api_item: dict[str, Any], db_row: dict[str, Any]) -> None:
    """逐字段比对接口记录与数据库记录，只比较双方都存在的字段。"""
    for db_field, api_field in DC_COLUMN_FIELDS.items():
        if api_field not in api_item:
            continue

        expected = normalize_db_value(api_item[api_field])
        actual = normalize_db_value(db_row.get(db_field))
        assert expected == actual, (
            f"DC 字段不一致：接口 {api_field}={expected!r}，"
            f"数据库 {db_field}={actual!r}"
        )
