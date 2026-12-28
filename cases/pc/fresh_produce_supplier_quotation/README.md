# 生鲜厂商报价系统

英文：Fresh Produce Supplier Quotation

## 目录用途

存放该模块的 PC 端接口自动化用例。

## 环境

- 业务域名：`http://rtmart-quote-portal.beta1.fn`
- 登录域名：`http://sso.beta1.fn`

模块与 URL 在 `config/config.yaml` 中一一对应：

```yaml
pc:
  default_module: "fresh_produce_supplier_quotation"
  modules:
    fresh_produce_supplier_quotation:
      base_url: "http://rtmart-quote-portal.beta1.fn"
      headers:
        Content-Type: "application/json;charset=UTF-8"
        Origin: "http://rtmart-quote-portal.beta1.fn"
        Referer: "http://rtmart-quote-portal.beta1.fn/"
```

新增模块时，在 `pc.modules` 下加同名配置，并用 `pc_module_client("<模块名>")` 取客户端。

## 登录

复用 PC 公共登录，不在本模块重复实现：

- `pc_token`：PC 登录 token，来自 SSO 响应的 `data.s`
- `pc_client`：已注入鉴权信息的客户端

报价门户实际鉴权方式：

- `Authorization: <token>`，不加 `Bearer`
- Cookie `s98r5h2s6v1m37o=<token>`

两者由 `conftest.py` 的 `_apply_auth_header()` 统一注入。

## 目录结构

```text
cases/pc/fresh_produce_supplier_quotation/
├── conftest.py                  # 本模块共享 fixture：导入文件、显式入参、写库清理
├── api/                         # 单接口测试，一个接口一个文件
│   ├── test_query_list.py       # POST /whitelist/queryList
│   ├── test_get_template.py     # GET  /whitelist/getTemplate
│   ├── test_import_preview.py   # POST /whitelist/importPreview
│   ├── test_import_confirm.py   # POST /whitelist/importConfirm
│   └── test_delete.py           # POST /whitelist/delete
└── flow/                        # 流程测试
    └── test_delete_import_query.py  # 有数据 → 删 → 导 → 查
```

鉴权、接口对象、数据库客户端等通用 fixture 在 `cases/conftest.py`；本模块 `conftest.py` 只放测试数据构造和写库清理。

## 用例组织

- 单接口用例放在 `api/`，一个接口一个文件，只校验该接口自身的契约和直接结果；需要入参时写显式 payload，不依赖其他接口。
- 流程用例放在 `flow/`，串联多个接口；happy 流程已落地。

`importConfirm` 的单接口用例：`api/test_import_confirm.py` 的 `TestWhitelistImportConfirm.test_导入白名单确认_显式入参`，用固定 payload 直接调接口，校验落库字段与商品主数据一致。

## 当前已覆盖接口

| 用例 | 文件 | 方法 | 路径 |
|---|---|---|---|
| 查询白名单列表（含 total 数据库比对） | `api/test_query_list.py` | POST | `/portal/quote/whitelist/queryList` |
| 按商品编码查询白名单与数据库一致性 | `api/test_query_list.py` | POST | `/portal/quote/whitelist/queryList` |
| 下载白名单模板 | `api/test_get_template.py` | GET | `/portal/quote/whitelist/getTemplate` |
| 导入白名单预览 | `api/test_import_preview.py` | POST | `/portal/quote/whitelist/importPreview` |
| 导入白名单确认（单接口·显式入参，写库，默认关闭） | `api/test_import_confirm.py` | POST | `/portal/quote/whitelist/importConfirm` |
| 删除白名单（单接口·软删，默认关闭） | `api/test_delete.py` | POST | `/portal/quote/whitelist/delete` |
| 白名单 happy 流程：有数据 → 删 → 导 → 查（写库，默认关闭） | `flow/test_delete_import_query.py` | POST | `delete` → `importPreview` → `importConfirm` |

查询用例覆盖列表、分页、空结果、软删过滤、入参校验、未登录、SQL 注入；列表和精准搜索都与数据库 `total` / 明细比对。

下载模板分两步：

1. `getTemplate` 返回 `.xlsx` 文件地址。
2. 用无鉴权客户端下载文件，校验 Content-Type、文件头、`Sheet1` 和表头 `区域/货号`。
3. 文件保存到 `logs/downloads/whitelist_template.xlsx`。

导入预览使用前置文件：

```text
data/pc/fresh_produce_supplier_quotation/whitelist_import.xlsx      # 固定文件回归：华北 3 行
data/pc/fresh_produce_supplier_quotation/whitelist_flow_import.xlsx # 流程用例：华东 3505095 单行
```

导入预览用例：

- 单行/多行有效文件：从 `items` 主数据动态取区域+货号，用 openpyxl 生成 xlsx
- 固定文件回归：`whitelist_import.xlsx`
- 文件格式：仅支持 `.xlsx`；`.xls` / `.txt` / `.csv` 拒绝
- 文件大小：上限 1MB；超过 1MB 按异常文件断言处理
- 表头按列位置解析，表头名称不参与校验
- 区域列必须是**数字单元格**，文本区域会被判为“区域不能为空”，映射见 `config/areas.yaml`
- 预览只读，所有用例断言执行前后白名单启用数不变
- 异常文件（空文件、损坏、超过 1MB）：允许成功无内容或错误，断言耗时 ≤3000ms、状态在 200/400/413/500、成功时 `total=0`、业务错误码 030301、DB 不变
- `test_导入预览_超过1MB_有效xlsx` 暂在 Jenkins 中跳过（后端当前返回 900 条预览数据而非拒绝，行为待确认）；本地仍会执行

响应时间按接口分类断言：

- 列表、精准搜索：`READ_LIST`，理想 2000ms / 绝对上限 5000ms
- 模板地址、文件下载：`READ_DETAIL`，理想 1000ms / 绝对上限 3000ms
- 导入预览：`WRITE_CREATE`，理想 1500ms / 绝对上限 3000ms

实现位于 `core/performance.py`，标准见 `skills/response-time-assertion/SKILL.md`。

## 导入确认

`importConfirm` 的单接口用例位于 `api/test_import_confirm.py` 的 `TestWhitelistImportConfirm`，第一条是正常冒烟用例。

- 数据：参数化 4 组「区域 + 货号」：华东 `4267689`、华北 `203149`、东北 `844771`、华南 `1001141`；华中暂无数据，暂不覆盖
- 每条用例传单条 payload，不调用 `importPreview`
- fixture 每次先查目标记录、快照并清空，结束后删除本次导入行并按快照恢复导入前状态，不假设数据一定不存在
- 断言：`body.total=1`、`lineNo/areaId/itemNo` 回显、`verResult="导入成功"`；目标记录 0→1；全表/区域启用数 +1；新行 `status=1`；名称/分类/条线与 `items` 主数据一致
- 不校验 `verStatus`、id、`create_id/update_id`、时间字段

`importConfirm` 会写库，默认关闭：

```yaml
write_api:
  import_confirm:
    enabled: false
```

- `enabled: true` 才会执行写库用例
- 已覆盖：正常导入、入参结构、额外字段、类型宽松（itemNo/areaId）、缺货号/区域、货号不存在、非法区域、重复货号、幂等/并发、区域隔离、未登录、SQL 注入（itemNo）
- 关键字段只校验区域和货号；verStatus/verResult/lineNo 等非关键字段不单独建用例
- 区域与货号不匹配用例已移除，待后端确认后再决定是否恢复
- 待确认：lineNo 重复、批量上限
- 门店归属不在此用例校验：商品与门店无直接关系，门店由上游在出库强配产单时通过 `base_goods_delivery_point` 下发

## 删除

`api/test_delete.py` 覆盖删除接口的单接口用例：

- 请求体是 id 数组，例如 `[152]`；响应 `body=true` 表示成功
- 删除为软删：记录仍在，`status` 由 `1` 变为 `9`
- 用例前置确保目标数据存在，结束后自动恢复，避免影响后续用例
- 该组用例始终执行；如需排除，使用 `-m "not destructive_write_api"`
- 覆盖场景：单条软删、启用数/列表总数减 1、审计字段、跨区域隔离、批量含不存在 id、并发删除

## 流程测试

`flow/test_delete_import_query.py` 覆盖 happy 流程：

```text
查询有数据 → 删除 → 查询为空 → 导入预览 → 确认导入 → 再查询
```

- 专用数据：华东（`area_id=1`）+ `3505095`
- 导入文件：`data/pc/fresh_produce_supplier_quotation/whitelist_flow_import.xlsx`
- 默认关闭，开启后才执行：

```yaml
write_api:
  whitelist_flow:
    enabled: false
```

- 查库只做 2 次兜底：删除后、导入后
- 删除为软删：接口返回后记录仍在，`status` 由 `1` 变为 `9`

## 数据库校验

数据库配置在 `config/databases.yaml` 的 `fresh_produce_supplier_quotation` 下。

白名单表：`non_win_item_whitelist`，只比较 `status=1` 的记录。

白名单按 `area_id + item_no` 唯一（业务默认规则），同一区域同一货号只有一条记录。

| 接口字段 | 数据库字段 |
|---|---|
| `id` | `id` |
| `areaId` | `area_id` |
| `itemNo` | `item_no` |
| `itemName` | `item_name` |
| `categoryName` | `category_name`（只比名称部分） |
| `lineName` | `line_code-line_name` |

说明：

- 接口 `categoryName` 的编码可能经过映射（例如数据库 `DC...` 映射为 `1993...`），因此只比较名称部分。
- `areaName` 在数据库中无对应字段，暂不比较。
- 总数对比：接口 `body.total` 与 `COUNT(*) WHERE area_id=1 AND status=1`。

## 约定

- 每个接口一个 Interface 类，放在 `interface/pc/fresh_produce_supplier_quotation/`。
- 用例只写接口调用和断言，请求体组装放在 Interface 层。
- 响应成功契约：`rsCode=00000000`、`msg=Success`。
