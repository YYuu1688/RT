# WMS 接口自动化测试框架

基于 `pytest + requests + Allure` 的接口自动化项目，采用 `配置 -> Client -> Interface -> Case` 分层：

- `core/` 只放通用能力，不写业务接口。
- `interface/` 维护接口路径与调用方法。
- `cases/` 只负责场景编排、入参与断言。
- 本地真实配置与凭据不进入仓库。

## 目录结构

```text
.
├── cases/                 # 业务用例与 pytest fixture
│   ├── conftest.py        # 全局 fixture：登录、客户端、数据库
│   ├── pc/                # PC 端用例
│   │   └── <module>/
│   │       ├── conftest.py    # 模块数据构造与写库清理
│   │       ├── api/           # 单接口用例，一个接口一个文件
│   │       └── flow/          # 流程用例，一个业务流程一个文件
│   └── pda/               # PDA 端用例
├── config/                # config.yaml 本地配置（账号、数据库、响应契约）
├── core/                  # 配置、请求、断言、日志、数据库等底层能力
│   └── auth/              # 登录鉴权：任意登录入参换 token
├── fixtures/              # 无状态解析工具、响应断言、模块 DB 校验辅助
├── interface/             # Interface Object 业务接口层
│   ├── pc/                # PC 端接口
│   └── pda/               # PDA 端接口
├── skills/                # 项目内协作与测试设计方法论（可选）
├── tests/unit/            # 底层通用能力单元测试，不依赖真实环境
├── run.py                 # 统一运行入口
├── pyproject.toml         # 项目元数据与 pytest 配置
├── requirements.txt       # 运行依赖
└── requirements-dev.txt   # 开发与报告依赖
```

运行产物统一生成在 `logs/`、`allure-results/`、`allure-report/`，这些目录不提交。

每次运行会创建独立日志目录：

```text
logs/<YYYYMMDD_HHMMSS>/
└── api-test_<HHMMSS>.log
```

## 分层职责

| 目录 | 职责 |
|---|---|
| `config/` | `pc` / `pda` 两套模块配置、响应契约、数据库连接 |
| `core/` | `RequestClient`、`ApiAssert`、`Config`、日志、鉴权、数据库封装 |
| `interface/` | 按 `pc/`、`pda/` 分模块，一类业务接口一个对象 |
| `cases/` | 按 `pc/`、`pda/` 分模块；模块内 `api/` 放单接口用例（一个接口一个文件），`flow/` 放流程用例 |
| `fixtures/` | 无状态解析工具、响应断言、模块 DB 校验辅助 |
| `tests/unit/` | 底层模块单测 |

## 用例组织与标记

- 单接口用例：`cases/<端>/<模块>/api/`，一个接口一个文件，只校验该接口自身契约和直接结果。
- 流程用例：`cases/<端>/<模块>/flow/`，串联多个接口，一个业务流程一个文件。
- 模块共享 fixture 放模块 `conftest.py`；登录、客户端、数据库等通用 fixture 放 `cases/conftest.py`。
- 模块内的接口清单、写库开关和数据文件说明见模块 `README.md`，例如 [cases/pc/fresh_produce_supplier_quotation/README.md](cases/pc/fresh_produce_supplier_quotation/README.md)。
- 全量用例矩阵（端 / 模块 / 接口 / 用例 / 传参 / 断言）见 [CASE_MATRIX.md](CASE_MATRIX.md)，每次改用例必须同步更新。

常用标记（已在 `pyproject.toml` 注册）：

| 标记 | 用途 |
|---|---|
| `smoke` | 冒烟用例 |
| `db` | 需要数据库一致性校验 |
| `flow` | 多接口串联的流程用例 |
| `write_api` | 会创建、更新、导出或推进业务状态 |
| `destructive_write_api` | 会删除或推进流程状态 |

写库用例默认关闭，执行前在 `config/config.yaml` 打开对应开关：

```yaml
write_api:
  import_confirm:
    enabled: false
  whitelist_flow:
    enabled: false
  wms_outbound_create:
    enabled: false
```

`delete` 用例由 fixture 自造数据并恢复，不设开关；需要时用 `-m "not destructive_write_api"` 排除。

普通回归建议排除破坏性用例：

```powershell
.\.venv\Scripts\python.exe -m pytest cases -m "not destructive_write_api"
```

## 鉴权模型

项目按 **PC / PDA / WMS** 三个项目拆分，各自独立域名和登录方式：

| 模块 | 客户端 fixture | 登录接口 | token 使用 |
|---|---|---|---|
| PC | `pc_client` / `pc_token` | `POST http://sso.beta1.fn/openapi/ssoLogin` | `Authorization: <token>` + Cookie `s98r5h2s6v1m37o` |
| PDA | `pda_client` / `pda_token` | 不调用登录，直接读取 `pda.token` | 请求体 `token` 字段 |
| WMS | `wms_client` / `wms_token` | `POST http://rt-e-wms-web-server.beta1.fn/api/v1/sso/login/web` | `Authorization: Bearer <accessToken>` |

- PC 登录入参：`pc.login.payload`；角色在 `pc.roles` 下配置静态 token、payload 或账号密码。
- PDA 登录入参：`pda.login.payload`；登录未返回 token 时使用 `pda.token` 兜底。
- WMS 登录入参：`wms.login.payload`，`username` + MD5 形式的 `password`；`wms.login.switch_dc_code` 可固定测试使用的配送中心（如 `8106`），登录后 `dcCode` 不一致时自动调用 `/api/v1/sso/switch` 切换。
- 调度平台（FLY-GEAR）：`flygear.login` 配置 CAS 登录页与账号密码；`flygear.jobs` 维护 Job 映射（`15238` = 统配预占库存）；`execution` 从登录页动态提取，Cookie 由 Session 维护。
- `api_client` 是 `pc_client` 的兼容别名。

可用 fixture：

| fixture | 说明 |
|---|---|
| `pc_client` / `pc_token` | PC 端客户端 / token |
| `pda_client` / `pda_token` | PDA 端客户端 / token |
| `wms_client` / `wms_token` | WMS 业务客户端 / token |
| `flygear_client` / `flygear_interface` | 调度平台客户端 / 登录后的接口对象 |
| `flygear_job_mapping` / `flygear_stock_allocate_job` | 调度平台 Job 映射 / 统配预占库存 Job |
| `api_client` | PC 客户端别名 |
| `role_token("admin")` | PC 角色 token |
| `role_client("admin")` | PC 角色独立客户端 |
| `role_tokens` / `role_sessions` | 全部角色 token / 会话 |

## PDA 接口

PDA 端接口使用独立域名和请求体 token，不注入 `Authorization`。当前**不调用登录接口**，`pda_token` 直接读取 `pda.token`：

```yaml
pda:
  base_url: "http://rtmart-mars-pdaapi-x.beta1.fn"
  headers:
    Content-Type: "application/json; charset=utf-8"
    User-Agent: "okhttp/4.9.3"
  token: "AUTO_..."          # 业务请求直接使用，过期后手动更新
  store_id: "1001"
  query_params:
    signature: "..."
    idempotent: "..."
  response:
    code_field: "errorCode"  # PDA 不使用 code/message
    success_codes: [0]
```

用例通过 `pda_client` 和 `pda_token` fixture 获取客户端与 token，示例见 [cases/pda/test_position.py](cases/pda/test_position.py)。如果以后需要恢复 PDA 登录，再增加 `pda.login` 配置并让 `pda_token` 调用登录。

## 全局区域映射

区域编码与名称统一维护在 `config/areas.yaml`：

```yaml
areas:
  "1": "华东"
  "2": "华北"
  "3": "东北"
  "4": "华中"
  "5": "华南"
```

用例可以直接注入 `area_mapping` fixture，或者使用 `core.area_config` 的 `area_name()` / `area_id()` 做转换。

## 响应契约

默认契约在 `config/config.yaml` 的 `response` 节点维护，启动时由 `cases/conftest.py` 注入 `ApiAssert` 与列表解析：

```yaml
response:
  code_field: "code"
  msg_field: "message"
  success_codes: [200]
  success_msgs: ["ok", "操作成功", "成功"]
  list_paths: ["data.list", "data.rows", "data", "rows", "list"]
```

- `ApiAssert.business_code()` / `business_msg()` 不再写死字段名。
- PDA 模块单独使用 `pda.response` 的 `errorCode=0`，断言时通过 `ApiAssert.business_code(response, expected=[0], field="errorCode")` 覆盖。
- `extract_entities()` 按 `list_paths` 依次尝试，兼容列表在 `data`、`data.list`、`rows` 等位置。
- 后端契约变化时只改配置，不改断言代码。

## 数据库断言

数据库连接按模块存放在 `config/databases.yaml`，与主配置分离，且不提交：

```yaml
default_module: "fresh_produce_supplier_quotation"

modules:
  fresh_produce_supplier_quotation:
    host: "127.0.0.1"
    port: 3306
    user: "readonly"
    password: "..."
    database: "quote"
    charset: "utf8mb4"
    connect_timeout: 5

  another_module:
    host: "127.0.0.1"
    port: 3306
    user: "readonly"
    password: "..."
    database: "another"
    charset: "utf8mb4"
    connect_timeout: 5
```

用例声明 fixture 即可：

```python
# 默认模块
def test_白名单与数据库一致(self, db_client):
    row = db_client.fetch_one("SELECT ... WHERE id = %s", (item_id,))
    ...

# 指定模块
def test_白名单与数据库一致(self, module_db_client):
    db = module_db_client("fresh_produce_supplier_quotation")
    row = db.fetch_one("SELECT ... WHERE id = %s", (item_id,))
    ...
```

- `db_client`：默认模块数据库客户端，模块取自 `default_module`。
- `module_db_client("模块名")`：指定模块数据库客户端。
- 未配置 `config/databases.yaml` 或对应模块时，fixture 自动 `pytest.skip`。
- 客户端是 session 级，模块内复用，运行结束统一关闭。
- 常用方法：`fetch_one`、`fetch_all`、`fetch_value`、`execute`。
- 数据库字段通常是 `snake_case`，接口是 `camelCase`，断言时手动映射。

## 初始化

### Windows PowerShell

```powershell
cd D:\code\srm-api-test-main\api-test
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

### macOS / Linux

```bash
cd api-test
python3 -m venv .venv
./.venv/bin/python -m pip install -r requirements-dev.txt
```

> PowerShell 执行当前目录下的程序必须带 `.\`，例如 `.\.venv\Scripts\python.exe`。写成 `.venv\Scripts\python.exe` 会报“无法加载模块 .venv”。

然后在 `config/config.yaml` 中填写：

- PC 登录入参：`pc.login.payload`（例如 `userId/areaCode/pwd/type`）
- PC 角色：`pc.roles.<role>.token`，或 `payload`，或 `username/password`
- PDA 登录入参：`pda.login.payload`；兜底 token：`pda.token`
- PC 模块地址：`pc.modules.<module>.base_url`；默认模块：`pc.default_module`
- PDA 地址：`pda.base_url`
- WMS 配置：`wms.*`（业务地址、登录入参、`dc_db_mapping`、token 前缀 `Bearer `）
- 调度平台配置：`flygear.*`（FLY-GEAR 地址、CAS 登录入参、`jobs` 映射）
- 超时与证书：`pc.timeout` / `pc.verify_ssl`、`pda.timeout` / `pda.verify_ssl`

`config/config.yaml` 是唯一的本地配置文件，已在 `.gitignore` 中，避免误提交。

## 快速验证

```powershell
# 1. 底层单测，不访问真实环境
.\.venv\Scripts\python.exe -m pytest tests/unit -m unit -q

# 2. 收集白名单模块用例，确认配置和导入正常
.\.venv\Scripts\python.exe -m pytest cases\pc\fresh_produce_supplier_quotation --collect-only -q

# 3. 执行只读接口用例（排除 write_api）
.\.venv\Scripts\python.exe -m pytest cases\pc\fresh_produce_supplier_quotation\api -m "not write_api" -s -v
```

预期：底层单测 18 passed；白名单模块收集 106 tests；第 3 步执行 62 个只读用例。

## 常用命令

完整命令清单见 [COMMANDS.md](COMMANDS.md)。

以下命令以 Windows PowerShell 为例；macOS/Linux 把 `.\.venv\Scripts\python.exe` 换成 `./.venv/bin/python`。

```powershell
# 只跑不依赖外部环境的单元测试
.\.venv\Scripts\python.exe -m pytest tests/unit -m unit

# 执行单个用例文件，不生成 Allure HTML 报告
.\.venv\Scripts\python.exe run.py test cases\pc\fresh_produce_supplier_quotation\api\test_query_list.py --no-report

# 只跑单接口用例（排除写库）
.\.venv\Scripts\python.exe -m pytest cases\pc\fresh_produce_supplier_quotation\api -m "not write_api"

# 跑流程用例（需先打开 write_api.whitelist_flow.enabled）
.\.venv\Scripts\python.exe -m pytest cases\pc\fresh_produce_supplier_quotation\flow -s -v

# 冒烟用例
.\.venv\Scripts\python.exe run.py test cases\ -m smoke --no-report

# 执行默认测试并生成 Allure 报告（需要本机安装 Allure CLI）
.\.venv\Scripts\python.exe run.py

# 基于已有 allure-results 生成报告
.\.venv\Scripts\python.exe run.py report

# 清理运行产物
.\.venv\Scripts\python.exe run.py clean

# 检查 Python、Java、Allure 运行环境
.\.venv\Scripts\python.exe run.py doctor
```

## 新增接口与用例

### 1. 新增 Interface

在 `interface/` 下新建文件，路径常量维护在类内：

```python
from __future__ import annotations

import requests

from interface.base_interface import BaseInterface


class WhitelistInterface(BaseInterface):
    QUERY_LIST_API = "/portal/quote/whitelist/queryList"

    def query_list(
        self,
        area_id: str = "1",
        page_no: int = 1,
        page_size: int = 100,
        headers: dict[str, str] | None = None,
    ) -> requests.Response:
        payload = {
            "areaId": str(area_id),
            "pageNo": page_no,
            "pageSize": page_size,
        }
        return self.request_api("POST", self.QUERY_LIST_API, payload=payload, headers=headers)
```

并在 `interface/__init__.py` 中导出。

### 2. 新增用例

单接口用例放 `cases/pc/<模块>/api/`，流程用例放 `cases/pc/<模块>/flow/`；一个接口或一个业务流程一个文件。下面以 `cases/pc/fresh_produce_supplier_quotation/api/test_query_list.py` 为例：

```python
import allure
import pytest

from core.assertion import ApiAssert
from core.performance import ApiCategory, assert_response_time_from_response
from fixtures.quote_assertions import QuoteAssert
from interface.pc.fresh_produce_supplier_quotation.whitelist_interface import (
    WhitelistInterface,
)


@allure.feature("生鲜厂商报价系统")
@pytest.mark.smoke
class TestWhitelistQueryList:
    @allure.title("查询白名单列表 POST /portal/quote/whitelist/queryList")
    def test_查询白名单列表(self, quote_whitelist_interface: WhitelistInterface) -> None:
        response = quote_whitelist_interface.query_list(
            area_id="1",
            page_no=1,
            page_size=100,
        )
        ApiAssert.status_code(response, 200)
        assert_response_time_from_response(response, ApiCategory.READ_LIST)
        QuoteAssert.success(response)
        QuoteAssert.pagination(response, page_no=1, page_size=100)
        QuoteAssert.whitelist_items(response, require_non_empty=True)
```

- 每个接口断言必须同时写响应时间断言，分类与阈值见 `core/performance.py` 和 `skills/response-time-assertion/`。
- 写库或破坏性用例加 `write_api` / `destructive_write_api` 标记，并加配置开关，默认关闭。
- PC 登录统一用 `pc_client` / `pc_token`，模块内不重复登录。
- 需要指定角色：用 `role_client("admin")`。
- 列表取数：`fixtures/api_helpers.py` 的 `require_first_id` / `require_detail_record`，环境没数据时会自动 `pytest.skip`。

## 开发规范

- 接口路径维护在 `interface/*.py` 类内常量，不写进 YAML。
- 单接口用例与流程用例分目录维护，一个接口或一个业务流程一个文件。
- 用例入参直接写在 `cases/` 中，优先 JSON 风格 dict；动态数据用类内 pytest fixture 表达来源。
- 每个接口断言必须同时写响应时间断言，不允许只写 HTTP 状态码或业务码。
- 写库、删除等破坏性用例默认关闭，必须加 `write_api` / `destructive_write_api` 标记和配置开关。
- 新增底层通用能力放到 `core/`，并同步补充 `tests/unit/`。
- 敏感字段（Authorization、Cookie、password、token）由 `RequestClient` 统一脱敏，新增敏感字段时同步维护脱敏集合。
- 不依赖接口文档生成器；接口由人工按实际调用维护，避免文档漂移。
- 目录职责、运行方式或配置规则变化时同步更新本 README。

## 常见问题

| 现象 | 处理 |
|---|---|
| PowerShell 报 `无法加载模块“.venv”` | 当前目录不对，或缺少 `.\` 前缀；先 `cd api-test`，再执行 `.\.venv\Scripts\python.exe ...` |
| 报“缺少登录入参” | 在 `config/config.yaml` 填写 `pc.login.payload` 或 `pda.login.payload` |
| 中文日志乱码 | 执行 `set PYTHONIOENCODING=utf-8` 或 `chcp 65001` |
| `Unknown pytest.mark.smoke` 警告 | 不影响运行；可在 `pyproject.toml` 的 `markers` 中注册 `smoke` |
