"""接口响应时间断言。

分类标准见 skills/response-time-assertion/SKILL.md。
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import warnings

import requests
from loguru import logger


class ApiCategory(str, Enum):
    READ_DETAIL = "读-单条/明细"
    READ_LIST = "读-列表/分页"
    READ_REPORT = "读-复杂报表/聚合"
    WRITE_UPDATE = "写-修改/删除"
    WRITE_CREATE = "写-普通新增"
    WRITE_CORE = "写-核心交易"
    WRITE_BATCH = "写-批量修改/删除"
    ASYNC_TRIGGER = "异步接口触发"


@dataclass(frozen=True)
class TimeThreshold:
    ideal_ms: int
    hard_ms: int


THRESHOLDS: dict[ApiCategory, TimeThreshold] = {
    ApiCategory.READ_DETAIL: TimeThreshold(1000, 3000),
    ApiCategory.READ_LIST: TimeThreshold(2000, 5000),
    ApiCategory.READ_REPORT: TimeThreshold(5000, 10000),
    ApiCategory.WRITE_UPDATE: TimeThreshold(1000, 3000),
    ApiCategory.WRITE_CREATE: TimeThreshold(1500, 3000),
    ApiCategory.WRITE_CORE: TimeThreshold(1000, 3000),
    ApiCategory.WRITE_BATCH: TimeThreshold(2000, 5000),
    ApiCategory.ASYNC_TRIGGER: TimeThreshold(200, 200),
}


@dataclass(frozen=True)
class ResponseTimeResult:
    category: ApiCategory
    actual_ms: int
    ideal_ms: int
    hard_ms: int
    status: str
    scenario: str = ""


def assert_response_time(
    category: ApiCategory,
    actual_ms: float,
    *,
    multiplier: float = 1.0,
    scenario: str = "",
) -> ResponseTimeResult:
    """按接口分类校验响应耗时。

    multiplier 用于深度分页、冷启动等特殊场景的临时降级。
    """
    if multiplier <= 0:
        raise ValueError("multiplier 必须大于 0")

    threshold = THRESHOLDS[category]
    ideal_ms = int(threshold.ideal_ms * multiplier)
    hard_ms = int(threshold.hard_ms * multiplier)
    actual = int(actual_ms)

    context = category.value
    if scenario:
        context = f"{context}（{scenario}，倍率 {multiplier}）"

    if actual > hard_ms:
        message = (
            f"[{context}] 响应耗时超过绝对上限："
            f"实际 {actual}ms，上限 {hard_ms}ms"
        )
        logger.error(message)
        raise AssertionError(message)

    if actual > ideal_ms:
        message = (
            f"[{context}] 响应耗时超过理想值："
            f"实际 {actual}ms，理想 {ideal_ms}ms，绝对上限 {hard_ms}ms"
        )
        logger.warning(message)
        warnings.warn(message, RuntimeWarning, stacklevel=2)
        status = "warn"
    else:
        status = "pass"

    logger.info(
        "[{}] 响应耗时断言通过：实际 {}ms / 理想 {}ms / 上限 {}ms",
        context,
        actual,
        ideal_ms,
        hard_ms,
    )
    return ResponseTimeResult(
        category=category,
        actual_ms=actual,
        ideal_ms=ideal_ms,
        hard_ms=hard_ms,
        status=status,
        scenario=scenario,
    )


def assert_response_time_from_response(
    response: requests.Response,
    category: ApiCategory,
    *,
    multiplier: float = 1.0,
    scenario: str = "",
) -> ResponseTimeResult:
    """从 requests.Response 的 elapsed 读取耗时并断言。"""
    return assert_response_time(
        category,
        response.elapsed.total_seconds() * 1000,
        multiplier=multiplier,
        scenario=scenario,
    )
