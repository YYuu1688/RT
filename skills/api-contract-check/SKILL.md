---
name: api-contract-check
description: >-
  维护一份独立的接口契约 JSON（URL、方法、路径、query、body、响应成功契约），
  在 pytest 每次运行时把每个 case 实际发出的请求与 JSON 对应条目逐字段比对，
  发现“用例请求漂移”或“接口约定变更未同步”。适用于接口自动化入参审查、
  接口重构回归、PC/PDA 多模块契约管理、联调阶段接口变更排查。
---

# 接口契约比对 Skill

## 1. 这个 skill 解决什么问题

接口自动化常见问题是：

- 接口路径、请求体字段悄悄变了，用例还在跑旧结构；
- 用例改了入参，但没有人知道是否偏离了接口约定；
- 多个模块（PC/PDA）各写各的，缺少统一的请求事实源；
- Code Review 时只能看代码，无法快速确认“实际发出去的请求是什么”。

本 skill 的做法是：**额外维护一份契约 JSON，每次运行 case 时把实际请求和契约逐字段比对**。

它不替代业务断言：

- 契约比对回答：**请求形状对不对**（URL、方法、路径、query、body）。
- 业务断言回答：**返回结果对不对**（状态码、业务码、数据结构、业务值）。

两者必须同时存在。

## 2. 核心原则

1. **契约是独立事实源**：契约 JSON 不放在 case 里，不随用例改动自动变化。
2. **只比请求，不比业务**：契约校验请求形状；响应正确性仍由 `ApiAssert` / `PdaAssert` 负责。
3. **动态字段显式声明**：token、签名、幂等键、时间戳不能写死，必须用 `$regex`、`$type` 或 `$ignore` 标注。
4. **失败必须可定位**：报错要给出 JSON 路径、期望值、实际值。
5. **契约先于用例**：接口变更时先改 JSON，再改用例；不允许反向自动回写契约。

## 3. 文件组织

按模块拆分，避免 PC/PDA 互相污染：

```text
contracts/
├── pc/
│   ├── login.json
│   └── fresh_produce_supplier_quotation.json
└── pda/
    └── position.json

core/
└── contract.py          # 契约加载、匹配、断言
```

契约文件建议放在项目根目录 `contracts/`，不要放进 `cases/`。

- **一个模块一个 JSON**，文件名等于模块名。
- 登录是共享能力，单独放 `pc/login.json`。
- 同一模块的接口都写在对应 JSON 的 `interfaces` 下，不跨模块混写。
- `module` 字段用于选择客户端：`pc_login` → `pc_login_client`，`pda` → `pda_client`，其他 PC 业务模块 → `pc_module_client(module)`。

## 4. 契约 JSON 格式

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

字段说明：

| 字段 | 含义 |
|---|---|
| `schema_version` | 契约格式版本，便于后续升级 |
| `module` | 所属模块，运行时用来选择对应 client |
| `interfaces.<key>` | 契约唯一键，case 通过 marker 关联 |
| `name` | 人类可读名称，失败信息里展示 |
| `method` | HTTP 方法 |
| `base_url_env` | 对应配置节点，例如 `pda.base_url`；只校验配置指向正确，不校验 host 字面量 |
| `path` | 接口路径，不含 query |
| `query` | 查询参数契约 |
| `body` | 请求体契约 |
| `response` | 响应成功契约，供业务断言复用 |

## 5. 匹配器

| 写法 | 含义 |
|---|---|
| `"7.9.10"` | 精确匹配 |
| `1` / `true` | 精确匹配 |
| `{ "$type": "string" }` | 只校验类型 |
| `{ "$regex": "^AUTO_" }` | 正则匹配 |
| `{ "$any": true }` | 任意值，只要字段存在 |
| `{ "$ignore": true }` | 字段可以不存在，存在也不校验 |
| `{ "$enum": ["1001", "2789"] }` | 枚举值 |
| `{ "$contains": "A001" }` | 列表或字符串包含 |
| `{ "$min_len": 1 }` | 列表/字符串最小长度 |
| `{ "$unordered": [...] }` | 列表忽略顺序 |

推荐用法：

- token、签名、幂等键：`$regex`，不要 `$ignore`；
- 设备信息、IP、版本号：`$ignore` 或 `$type`，避免环境差异导致误报；
- 业务主键（storeNo、warehouseNo）：精确匹配或 `$enum`；
- 列表类 body：优先 `$unordered`，避免顺序变化误报。

## 6. 用例如何关联契约

推荐用 pytest marker，显式、稳定、不依赖命名约定：

```python
@pytest.mark.contract("pda.position.list")
def test_查询库位列表(self, pda_interface, pda_token):
    ...
```

在 `pyproject.toml` 注册：

```toml
markers = [
    "contract_check: 与 contracts/**/*.json 做请求契约比对",
]
```

也可以使用 fixture 方式：

```python
def test_查询库位列表(self, contract, pda_interface, pda_token):
    contract.expect("pda.position.list")
    ...
```

两种方式选一种，不要混用。

## 7. 运行时机制

```text
pytest 启动
  -> 加载 contracts/**/*.json
  -> 用例声明 @pytest.mark.contract("pda.position.list")
  -> RequestClient 记录本次实际请求
  -> 用例结束后，按 marker 找到契约
  -> 逐字段比对 method / path / query / body
  -> 不一致：strict 模式 fail；warn 模式记录告警
  -> 把期望值与实际值附到 Allure
```

关键实现点：

1. `RequestClient` 在发送请求前记录结构化请求对象：

```python
@dataclass
class RequestRecord:
    method: str
    base_url: str
    path: str
    query: dict[str, Any]
    body: Any
    headers: dict[str, str]
```

2. `core/contract.py` 负责加载、匹配、生成 diff。
3. `conftest.py` 用 autouse fixture 或 `pytest_runtest_makereport` hook 在用例结束后执行比对。
4. 按契约的 `module` 选择 `pc_client` 或 `pda_client`，不要全局只记录一个 client。

## 8. 失败输出示例

```text
契约不匹配：pda.position.list（查询库位列表）

[body.data.storeNo]
  期望： "1001"
  实际： "2789"

[query.signature]
  期望： 匹配正则 ^[0-9a-f]{32}$
  实际： 缺失

[body.token]
  期望： 匹配正则 ^AUTO_[0-9a-f-]+$
  实际： "INVALID"
```

失败信息必须包含：

- 契约 key 和名称
- JSON 路径
- 期望值或匹配器
- 实际值

## 9. 配置

建议在 `config/config.yaml` 增加：

```yaml
contract:
  enabled: true
  mode: "strict"          # strict | warn
  dir: "contracts"
  allow_extra_body_fields: true
```

- `strict`：不一致直接失败；
- `warn`：只记录，不阻断，适合刚接入时观察；
- `allow_extra_body_fields`：请求体多出字段是否允许。建议先开后关，避免一次性失败过多。

## 10. 接入步骤

1. 按模块新建 `contracts/<模块>/<模块>.json`，先录入当前已稳定的接口；登录单独放 `contracts/pc/login.json`。
2. 新增 `core/contract.py`：加载 JSON、匹配器、diff 输出。
3. 给 `RequestClient` 增加 `last_request` 结构化记录。
4. 在 `cases/conftest.py` 增加契约比对 fixture 或 hook。
5. 在 `pyproject.toml` 注册 `contract_check` marker。
6. 给现有 case 加 `@pytest.mark.contract("<key>")`。
7. 先跑 `mode: warn`，根据实际请求修正 JSON；稳定后切 `strict`。
8. 把契约比对加入 CI。

## 11. 维护流程

- 接口变更时，**先改对应模块的 `contracts/<模块>/*.json`，再改 Interface/Case**。
- 契约 JSON 不自动回写；自动回写会让校验失去意义。
- 每次新增接口，同步新增契约条目和 case marker。
- 定期统计契约覆盖率：`有 contract marker 的 case / 全部 case`。
- 动态字段必须写明匹配规则，禁止为了跑通大面积 `$ignore`。
- 多环境只比 path/body，不比 host；host 由 `base_url_env` 对应的配置保证。

## 12. 边界与风险

- **契约与 Interface 重复**：两者都可能漂移。缓解方式是契约优先、代码评审、后续考虑从 Interface 生成契约。
- **动态值过多**：会导致校验形同虚设。要求至少保留业务主键、版本号、路径、方法等稳定字段。
- **不能替代业务断言**：契约只证明请求形状，不证明返回正确。
- **不要存敏感值**：密码、真实 token 用 `$regex` 或从配置读取，不写进契约。
- **并发/xdist**：请求记录必须绑定当前 worker 和 client，不能全局共享。
- **重试**：建议记录并校验最后一次实际发送的请求；如果重试间参数会变，需要单独声明。
- **签名/幂等参数**：注明来源和失效风险，使用 `$regex`，不要固定抓包值。

## 13. 实施清单

- [ ] 建立 `contracts/` 和按模块拆分的 JSON
- [ ] 定义契约 schema 与匹配器
- [ ] 实现 `core/contract.py`
- [ ] `RequestClient` 记录结构化请求
- [ ] `conftest` 接入自动比对
- [ ] 注册 pytest marker
- [ ] 第一批 case 加契约
- [ ] 先 `warn` 后 `strict`
- [ ] 接入 CI 和覆盖率统计

详细 JSON schema、匹配器实现和代码骨架见 [reference.md](reference.md)。
