from __future__ import annotations

from typing import Any


def extract_json_path(payload: Any, path: str, default: Any = None) -> Any:
    """从字典或列表中按点号路径提取字段。"""
    current = payload
    for part in path.split("."):
        if isinstance(current, dict):
            current = current.get(part, default)
        elif isinstance(current, list) and part.isdigit():
            index = int(part)
            if index >= len(current):
                return default
            current = current[index]
        else:
            return default
    return current


def find_values_by_key(payload: Any, target_key: str) -> list[Any]:
    """递归搜索对象中同名字段的值。"""
    values: list[Any] = []
    if isinstance(payload, dict):
        for key, value in payload.items():
            if key == target_key:
                values.append(value)
            values.extend(find_values_by_key(value, target_key))
    elif isinstance(payload, list):
        for item in payload:
            values.extend(find_values_by_key(item, target_key))
    return values


DEFAULT_ENTITY_PATHS: tuple[str, ...] = (
    "data.entities",
    "data.list",
    "data.rows",
    "resultData.entities",
    "resultData.list",
    "resultData.rows",
    "entities",
    "list",
    "rows",
    "data",
)

_entity_paths: tuple[str, ...] = DEFAULT_ENTITY_PATHS


def configure_entity_paths(paths: list[str] | tuple[str, ...] | None) -> None:
    """按 response.list_paths 配置调整列表实体提取顺序。"""
    global _entity_paths
    cleaned = tuple(str(path).strip() for path in (paths or ()) if str(path).strip())
    if cleaned:
        _entity_paths = cleaned


def extract_entities(
    payload: dict[str, Any],
    list_path: str | None = None,
    list_paths: list[str] | tuple[str, ...] | None = None,
) -> list[dict[str, Any]]:
    """兼容常见列表接口结构，提取实体列表。"""
    candidate_paths = [list_path] if list_path else []
    candidate_paths.extend(list_paths if list_paths is not None else _entity_paths)

    for path in candidate_paths:
        if not path:
            continue
        result = extract_json_path(payload, path)
        if isinstance(result, list):
            return [item for item in result if isinstance(item, dict)]
    return []
