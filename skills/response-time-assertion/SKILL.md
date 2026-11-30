---
name: response-time-assertion
description: >-
  接口响应时间断言规范。按接口类型（GET 明细/列表/报表、写操作、异步触发）
  使用理想值和绝对上限做分层判断，支持深度分页、冷启动等特殊场景的倍率降级。
  只关注耗时阈值与断言，不涉及业务逻辑验证。
---

# 接口响应时间断言

系统是分布式架构，接口耗时受跨服务 RPC、数据库分库分表、分布式锁、冷启动等影响。
本 skill 只定义“耗时断言”标准，不处理业务正确性。

## 1. 阈值标准

| 分类标识 | 场景 | 理想值 | 绝对上限 |
|---|---|---:|---:|
| `READ_DETAIL` | 读-单条/明细查询 | 1000ms | 3000ms |
| `READ_LIST` | 读-列表/分页查询 | 2000ms | 5000ms |
| `READ_REPORT` | 读-复杂报表/聚合统计 | 5000ms | 10000ms |
| `WRITE_UPDATE` | 写操作：修改/删除 | 1000ms | 3000ms |
| `WRITE_CREATE` | 写操作：普通新增 | 1500ms | 3000ms |
| `WRITE_CORE` | 写操作：核心交易（订单/支付） | 1000ms | 3000ms |
| `WRITE_BATCH` | 写操作：批量修改/删除 | 2000ms | 5000ms |
| `ASYNC_TRIGGER` | 异步接口触发（返回 taskId） | 200ms | 200ms |

判断规则：

```text
actual <= 理想值          -> PASS
理想值 < actual <= 绝对上限 -> WARN（软断言，记录日志，不失败）
actual > 绝对上限          -> FAIL（直接断言失败）
```

`ASYNC_TRIGGER` 没有理想值缓冲：超过 200ms 直接失败。

## 2. 接口分类怎么选

- 单条查询、详情、模板地址：`READ_DETAIL`
- 列表、分页、精准搜索：`READ_LIST`
- 报表、聚合、统计、导出预览：`READ_REPORT`
- 修改、删除、状态推进：`WRITE_UPDATE`
- 普通新增、导入：`WRITE_CREATE`
- 订单、支付、核心交易：`WRITE_CORE`
- 批量操作：`WRITE_BATCH`
- 返回 taskId、立即返回的异步任务：`ASYNC_TRIGGER`

拿不准时按“主链路风险”归类，并在用例注释里写明依据。

## 3. 可复用实现

项目实现位于 `core/performance.py`：

```python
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
    """直接从 requests.Response 取 elapsed 并校验。"""
    return assert_response_time(
        category,
        response.elapsed.total_seconds() * 1000,
        multiplier=multiplier,
        scenario=scenario,
    )
```

## 4. 调用示例

```python
from core.performance import ApiCategory, assert_response_time_from_response

# 列表查询：实际 1800ms -> PASS
assert_response_time_from_response(response, ApiCategory.READ_LIST)

# 列表查询：实际 3500ms -> WARN，不失败
assert_response_time_from_response(response, ApiCategory.READ_LIST)

# 列表查询：实际 6000ms -> AssertionError
assert_response_time_from_response(response, ApiCategory.READ_LIST)

# 深度分页：允许 1.5 倍
assert_response_time_from_response(
    response,
    ApiCategory.READ_LIST,
    multiplier=1.5,
    scenario="深度分页 pageNo=50",
)

# 冷启动：允许 2 倍
assert_response_time_from_response(
    response,
    ApiCategory.READ_DETAIL,
    multiplier=2.0,
    scenario="服务冷启动",
)

# 异步触发：超过 200ms 直接失败
assert_response_time_from_response(response, ApiCategory.ASYNC_TRIGGER)
```

## 5. 当前项目映射示例

| 接口 | 分类 |
|---|---|
| `GET /portal/quote/whitelist/getTemplate` | `READ_DETAIL` |
| `GET 文件网关下载 xlsx` | `READ_DETAIL` |
| `POST /portal/quote/whitelist/queryList` 列表 | `READ_LIST` |
| `POST /portal/quote/whitelist/queryList` 精准搜索 | `READ_LIST` |
| `POST /portal/quote/whitelist/importPreview` | `WRITE_CREATE` |
| PC SSO 登录 | `WRITE_CORE` |
| PDA 库位列表 | `READ_LIST` |
| 返回 taskId 的异步接口 | `ASYNC_TRIGGER` |

## 6. 特殊场景

### 深度分页

```python
multiplier=1.5 或 2.0
scenario="深度分页 pageNo=50"
```

### 冷启动

```python
multiplier=2.0
scenario="冷启动首次请求"
```

### 批量操作

优先使用 `WRITE_BATCH`，不要用 `WRITE_CREATE` 硬套。

### 异步接口

只断言“触发”耗时，不等待任务完成：

```python
assert_response_time_from_response(response, ApiCategory.ASYNC_TRIGGER)
```

任务结果由后续轮询或数据库验证覆盖。

## 7. 注意事项

1. `response.elapsed` 是客户端观测耗时，包含网络、网关和服务端处理。
2. 只断言最终响应，不把重试前的失败耗时算进去。
3. 首次请求可能受连接建立、缓存冷启动影响，必要时用 `multiplier` 并写明 `scenario`。
4. WARN 是软断言，不阻断用例；但必须进入日志，便于后续收紧阈值。
5. 阈值调整要有依据，不要为了跑通用 `multiplier` 掩盖性能问题。
6. 异步接口不要把 200ms 上限套到后续任务查询接口上。

## 8. 验收清单

- [ ] 每个接口用例都有响应时间断言
- [ ] 接口分类选择正确
- [ ] 超过绝对上限会失败
- [ ] 超过理想值但未超上限会产生 WARN 日志
- [ ] 特殊场景的 `multiplier` 和 `scenario` 已写明
- [ ] 异步接口只断言触发耗时
