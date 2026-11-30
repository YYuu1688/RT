"""接口响应解析与列表数据提取。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pytest
import requests

from core.assertion import ApiAssert
from core.utils import extract_entities, extract_json_path


@dataclass(frozen=True)
class SupplierSnapshot:
    """供应商轻量快照。"""

    id: int
    name: str
    area_type: int


def is_enabled(value: Any) -> bool:
    """解析配置开关：兼容 bool 以及 1/true/yes/y/on 等字符串写法。"""
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "y", "on"}


def parse_json_body(response: requests.Response) -> dict[str, Any]:
    try:
        payload = response.json()
    except Exception as exc:
        raise AssertionError(f"响应不是合法 JSON：{response.text}") from exc
    if not isinstance(payload, dict):
        raise AssertionError(f"响应根节点应为对象，实际类型：{type(payload).__name__}")
    return payload


def assert_api_success(response: requests.Response) -> dict[str, Any]:
    """断言 HTTP 与业务 code 成功，返回 JSON 根对象。"""
    ApiAssert.status_code(response, 200)
    ApiAssert.business_code(response)
    return parse_json_body(response)


def extract_list_items(body: dict[str, Any]) -> list[dict[str, Any]]:
    return extract_entities(body)


def extract_first_id(body: dict[str, Any], *, id_field: str = "id") -> int | None:
    items = extract_list_items(body)
    if not items:
        return None
    raw_id = items[0].get(id_field)
    if raw_id is None:
        return None
    return int(raw_id)


def require_first_record(response: requests.Response, *, skip_label: str = "业务数据") -> dict[str, Any]:
    """从列表响应取第一条记录；无可用数据时跳过当前用例。"""
    body = assert_api_success(response)
    items = extract_list_items(body)
    if not items:
        pytest.skip(f"环境中无可用{skip_label}：列表为空")
    return items[0]


def require_first_id(
    response: requests.Response,
    *,
    id_field: str = "id",
    skip_label: str = "业务数据",
) -> int:
    """从列表响应取第一条 id；无可用数据时跳过当前用例。"""
    body = assert_api_success(response)
    entity_id = extract_first_id(body, id_field=id_field)
    if entity_id is None:
        pytest.skip(f"环境中无可用{skip_label}：列表为空或缺少 {id_field}")
    return entity_id


def extract_detail_record(body: dict[str, Any]) -> dict[str, Any] | None:
    """详情接口常见返回：data 为对象，或 data.list[0]。"""
    data = extract_json_path(body, "data")
    if isinstance(data, dict) and data:
        if "id" in data:
            return data
        nested = data.get("list")
        if isinstance(nested, list) and nested and isinstance(nested[0], dict):
            return nested[0]
    items = extract_list_items(body)
    return items[0] if items else None


def require_detail_record(response: requests.Response, *, skip_label: str = "业务数据") -> dict[str, Any]:
    """从详情响应取实体；无可用详情时跳过当前用例。"""
    body = assert_api_success(response)
    record = extract_detail_record(body)
    if not record:
        pytest.skip(f"环境中无可用{skip_label}详情数据")
    return record


def require_first_file_id(response: requests.Response, *, skip_label: str = "附件") -> str:
    """从列表或详情响应取第一个非空 file_id；无可用附件时跳过当前用例。"""
    body = assert_api_success(response)
    for item in extract_list_items(body):
        file_id = item.get("file_id")
        if file_id:
            return str(file_id)
    record = extract_detail_record(body)
    if record and record.get("file_id"):
        return str(record["file_id"])
    pytest.skip(f"环境中无可用{skip_label}：响应中未找到 file_id")
