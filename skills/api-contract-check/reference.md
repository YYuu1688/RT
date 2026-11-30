# 接口契约比对 — 参考实现

本文是 [SKILL.md](SKILL.md) 的落地细节，包含 JSON schema、匹配器实现、请求记录和 conftest 接入骨架。

## 1. 契约文件示例

`contracts/pda/position.json`：

```json
{
  "schema_version": 1,
  "module": "pda",
  "interfaces": {
    "pda.position.list": {
      "name": "查询库位列表",
      "method": "POST",
      "base_url_env": "pda.base_url",
      "path": "/app/unified/forwarding/hdOffQryPositionList",
      "query": {
        "signature": { "$regex": "^[0-9a-f]{32}$" },
        "idempotent": { "$regex": "^[0-9a-f]{32}$" }
      },
      "body": {
        "appVersionNo": "7.9.10",
        "data": { "storeNo": "1001" },
        "deviceId": "25073M00F8",
        "osType": 1,
        "storeId": "1001",
        "token": { "$regex": "^AUTO_[0-9a-f-]+$" },
        "viewSize": "480x728",
        "warehouseNo": "10",
        "ipAddr": { "$ignore": true },
        "osVersionNo": { "$ignore": true }
      },
      "response": {
        "code_field": "errorCode",
        "success_codes": [0],
        "success_flag": "success",
        "data_path": "data.positionList"
      }
    }
  }
}
```

PC 业务模块放在 `contracts/pc/<模块>.json`，例如 `contracts/pc/fresh_produce_supplier_quotation.json`；`module` 填模块名，`base_url_env` 用该模块的配置路径，例如 `pc.modules.fresh_produce_supplier_quotation.base_url`。PC 登录单独放 `contracts/pc/login.json`，`module` 填 `pc_login`。

## 2. 匹配器语义

| 匹配器 | 语义 |
|---|---|
| `{ "$ignore": true }` | 不校验，字段可缺失 |
| `{ "$any": true }` | 字段必须存在，值任意 |
| `{ "$type": "string" }` | 校验类型：`string` / `int` / `float` / `bool` / `list` / `dict` |
| `{ "$regex": "..." }` | 字符串正则匹配 |
| `{ "$enum": [..] }` | 值必须在枚举内 |
| `{ "$contains": "..." }` | 字符串或列表包含目标值 |
| `{ "$min_len": 1 }` | 列表/字符串最小长度 |
| `{ "$unordered": [..] }` | 列表忽略顺序，按元素匹配 |
| 普通值 | 精确匹配 |
| 普通对象 | 递归逐字段匹配，允许额外字段 |

## 3. 匹配器实现骨架

`core/contract.py`：

```python
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from core.config_loader import Config


def load_contracts(config: Config) -> dict[str, dict[str, Any]]:
    """递归加载 contracts/**/*.json，返回 {契约 key: 契约条目}。"""
    contract_dir = Path(config.get("contract.dir", "contracts"))
    entries: dict[str, dict[str, Any]] = {}

    for file in sorted(contract_dir.rglob("*.json")):
        data = json.loads(file.read_text(encoding="utf-8"))
        module = str(data.get("module") or file.stem)
        for key, entry in (data.get("interfaces") or {}).items():
            entries[str(key)] = {**entry, "module": module}
    return entries


def match_value(expected: Any, actual: Any, path: str) -> list[str]:
    """递归比对契约值与实际值，返回错误描述列表。"""
    errors: list[str] = []

    # 匹配器对象：以 $ 开头
    if isinstance(expected, dict) and any(str(k).startswith("$") for k in expected):
        if expected.get("$ignore"):
            return errors

        if expected.get("$any"):
            return errors

        if "$type" in expected:
            type_map = {
                "string": str,
                "int": int,
                "float": (int, float),
                "bool": bool,
                "list": list,
                "dict": dict,
            }
            target = type_map.get(str(expected["$type"]))
            if target and not isinstance(actual, target):
                errors.append(
                    f"[{path}] 期望类型：{expected['$type']}，实际：{type(actual).__name__}"
                )
            return errors

        if "$regex" in expected:
            if not isinstance(actual, str) or not re.search(str(expected["$regex"]), actual):
                errors.append(
                    f"[{path}] 期望匹配正则：{expected['$regex']}，实际：{actual!r}"
                )
            return errors

        if "$enum" in expected:
            if actual not in expected["$enum"]:
                errors.append(
                    f"[{path}] 期望枚举：{expected['$enum']}，实际：{actual!r}"
                )
            return errors

        if "$contains" in expected:
            if actual is None or expected["$contains"] not in actual:
                errors.append(
                    f"[{path}] 期望包含：{expected['$contains']!r}，实际：{actual!r}"
                )
            return errors

        if "$min_len" in expected:
            try:
                ok = len(actual) >= int(expected["$min_len"])
            except TypeError:
                ok = False
            if not ok:
                errors.append(
                    f"[{path}] 期望最小长度：{expected['$min_len']}，实际：{actual!r}"
                )
            return errors

        if "$unordered" in expected:
            if not isinstance(actual, list):
                errors.append(f"[{path}] 期望列表，实际：{type(actual).__name__}")
                return errors
            expected_items = list(expected["$unordered"])
            if len(expected_items) != len(actual):
                errors.append(
                    f"[{path}] 列表长度不一致，期望：{len(expected_items)}，实际：{len(actual)}"
                )
            return errors

        errors.append(f"[{path}] 未知匹配器：{expected}")
        return errors

    # 普通对象：递归匹配，允许实际对象存在额外字段
    if isinstance(expected, dict):
        if not isinstance(actual, dict):
            errors.append(f"[{path}] 期望对象，实际：{type(actual).__name__}")
            return errors
        for key, expected_value in expected.items():
            child_path = f"{path}.{key}" if path else key
            if key not in actual:
                errors.append(f"[{child_path}] 缺失")
                continue
            errors.extend(match_value(expected_value, actual[key], child_path))
        return errors

    # 普通列表：按下标匹配
    if isinstance(expected, list):
        if not isinstance(actual, list):
            errors.append(f"[{path}] 期望列表，实际：{type(actual).__name__}")
            return errors
        for index, expected_value in enumerate(expected):
            child_path = f"{path}[{index}]"
            if index >= len(actual):
                errors.append(f"[{child_path}] 缺失")
                continue
            errors.extend(match_value(expected_value, actual[index], child_path))
        return errors

    # 普通值：精确匹配
    if expected != actual:
        errors.append(f"[{path}] 期望：{expected!r}，实际：{actual!r}")
    return errors
```

## 4. 请求记录

`core/request_client.py` 增加结构化请求记录：

```python
from dataclasses import dataclass

@dataclass(frozen=True)
class RequestRecord:
    method: str
    base_url: str
    path: str
    query: dict[str, Any]
    json: Any
    headers: dict[str, str]
```

在 `RequestClient.__init__` 初始化 `self.last_request: RequestRecord | None = None`，在 `request()` 发送前赋值：

```python
self.last_request = RequestRecord(
    method=method_upper,
    base_url=self.base_url,
    path=path,
    query=dict(query_params or {}),
    json=json_payload,
    headers=self._redact_headers(request_headers),
)
```

不要记录敏感头明文；契约默认也不校验 `Authorization` / `Cookie`。

## 5. 契约比对

`core/contract.py` 增加：

```python
def assert_request(
    record: Any,
    contract: dict[str, Any],
    config: Config,
) -> list[str]:
    """比对实际请求与契约，返回错误列表。"""
    errors: list[str] = []

    if record is None:
        return ["未记录到请求，无法进行契约比对"]

    if record.method != str(contract["method"]).upper():
        errors.append(
            f"[method] 期望：{contract['method']}，实际：{record.method}"
        )

    if record.path != contract["path"]:
        errors.append(
            f"[path] 期望：{contract['path']}，实际：{record.path}"
        )

    base_url_env = contract.get("base_url_env")
    if base_url_env:
        expected_base = str(config.get_env(str(base_url_env), "") or "").rstrip("/")
        actual_base = str(record.base_url or "").rstrip("/")
        if expected_base and actual_base != expected_base:
            errors.append(
                f"[base_url] 期望：{expected_base}，实际：{actual_base}"
            )

    errors.extend(match_value(contract.get("query", {}), record.query, "query"))
    errors.extend(match_value(contract.get("body", {}), record.json, "body"))
    return errors


def format_diff(key: str, contract: dict[str, Any], errors: list[str]) -> str:
    title = f"契约不匹配：{key}（{contract.get('name', '')}）"
    return "\n".join([title, "", *errors])
```

## 6. conftest 自动比对

`cases/conftest.py` 增加 autouse fixture：

```python
@pytest.fixture(autouse=True)
def contract_check(request, project_config):
    """按 marker 自动比对本次用例发出的请求与契约。"""
    marker = request.node.get_closest_marker("contract")
    if marker is None:
        yield
        return

    yield

    if not project_config.get("contract.enabled", True):
        return

    key = str(marker.args[0])
    contracts = load_contracts(project_config)
    contract = contracts.get(key)
    if contract is None:
        pytest.fail(f"未找到契约：{key}", pytrace=False)

    # 按契约 module 选择 client：
    # pc_login -> pc_login_client；pda -> pda_client；其他 PC 业务模块 -> pc_module_client(module)
    module = contract["module"]
    if module == "pc_login":
        client = request.getfixturevalue("pc_login_client")
    elif module == "pda":
        client = request.getfixturevalue("pda_client")
    else:
        client = request.getfixturevalue("pc_module_client")(module)
    record = getattr(client, "last_request", None)
    errors = assert_request(record, contract, project_config)
    if not errors:
        return

    message = format_diff(key, contract, errors)
    if str(project_config.get("contract.mode", "strict")) == "strict":
        pytest.fail(message, pytrace=False)
    logger.warning(message)
```

注意：

- 一个 case 对应一个 marker、一个主请求；多请求场景建议在 case 内显式调用 `assert_request`。
- `last_request` 记录的是该 client 最后一次请求；登录使用独立 client，不会覆盖业务 client。
- `xdist` 下每个 worker 独立运行，client 也是进程内对象，不会互相污染。

## 7. 用例写法

```python
@pytest.mark.contract("pda.position.list")
def test_查询库位列表(self, pda_interface, pda_token):
    response = pda_interface.query_position_list_by_store(token=pda_token)

    ApiAssert.status_code(response, 200)
    ApiAssert.business_code(response, expected=[0], field="errorCode")
    PdaAssert.success(response)
    PdaAssert.position_list(response, require_non_empty=True)
```

契约比对在用例结束后自动执行，不需要在 case 里写额外代码。

## 8. 注册 marker

`pyproject.toml`：

```toml
markers = [
    "contract_check: 与 contracts/**/*.json 做请求契约比对",
]
```

## 9. 首次接入建议

1. 先选 3~5 个稳定接口录入契约。
2. `contract.mode: warn` 跑一轮，收集误报。
3. 调整 `$ignore` / `$regex`，不要一开始就大面积忽略。
4. 稳定后切 `strict`，并接入 CI。
5. 每次接口变更，先改契约，再改用例。

## 10. 自测契约校验器

契约校验器本身也需要单测，至少覆盖：

- 精确值匹配成功/失败
- `$regex` 成功/失败
- `$type` 成功/失败
- 缺失字段
- 列表长度不一致
- `$unordered` 成功/失败
- `$ignore` 不报错

建议放在 `tests/unit/test_contract.py`，用普通 dict 作为实际请求，不依赖真实环境。
