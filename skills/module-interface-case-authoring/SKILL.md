---
name: module-interface-case-authoring
description: >-
  当需要为 PC/PDA 的某个业务模块新增接口自动化用例时使用。覆盖从 curl 抓包到
  模块 URL 配置、Interface 封装、断言封装、列表 total 数据库比对、精准搜索逐字段
  比对、契约 JSON、日志调试和验收清单的完整流程。
---

# 模块接口用例编写流程

以“生鲜厂商报价系统 - 白名单接口”为样板，提炼出可复用的编写顺序。

## 0. 输入材料

开始前先拿到：

- 接口 curl（URL、方法、header、query、body）
- 一次真实响应
- 模块名（英文下划线，例如 `fresh_produce_supplier_quotation`）
- 对应数据库和表（如果要做数据比对）
- 登录是否复用公共 fixture

## 1. 确定模块名和目录

```text
cases/pc/<module>/
interface/pc/<module>/
config: pc.modules.<module>
contracts/pc/<module>.json
```

模块名统一用英文下划线，cases、interface、config、contracts 四处保持一致。

## 2. 配置模块 URL 和鉴权

PC 公共登录和鉴权放 `pc.login` / `pc.auth`，模块只配自己的 URL 和请求头：

```yaml
pc:
  default_module: "<module>"
  auth: { header_name: "Authorization", value_prefix: "", cookie_name: "..." }
  login: { ... }
  modules:
    <module>:
      base_url: "http://<module-host>"
      headers:
        Content-Type: "application/json;charset=UTF-8"
        Origin: "http://<module-host>"
        Referer: "http://<module-host>/"
```

要点：

- 不同模块不同 `base_url`，不要共用一个 `pc.base_url`。
- 登录 token 在 `data.s` 这类非标准字段时，用 `pc.login.token_paths` 精确提取。
- Cookie 鉴权时，`pc.auth.cookie_name` 配置 Cookie 名，`_apply_auth_header()` 同时注入头和 Cookie。

## 3. 编写 Interface

只负责“怎么调用”，不写断言：

```python
class XxxInterface(BaseInterface):
    QUERY_LIST_API = "/portal/xxx/queryList"

    def query_list(self, area_id="1", page_no=1, page_size=100, item_no=None, headers=None):
        payload = {"areaId": str(area_id), "pageNo": page_no, "pageSize": page_size}
        if item_no:
            payload["itemNo"] = str(item_no)
        return self.request_api("POST", self.QUERY_LIST_API, payload=payload, headers=headers)
```

## 4. 封装断言

一个模块一个断言类，保持一行式调用：

```python
QuoteAssert.success(response)        # rsCode=00000000、msg=Success
QuoteAssert.pagination(response, page_no=1, page_size=100)
QuoteAssert.whitelist_items(response, require_non_empty=True)
```

断言类只关心响应结构，不关心数据库。

## 5. 设计用例

每条用例的断言块必须包含响应时间断言，标准见 8.5，不允许只写 HTTP 状态码或业务码。

### 列表用例

列表用例做：

- 接口契约断言
- 数据库 `total` 比对

不做逐条字段比对，避免全量数据比较过重。

### 精准搜索用例

精准搜索用例做：

- 接口契约断言
- 数据库 `total` 比对
- 数据库明细与接口 `list` 逐条字段比对

```python
db_total = count_whitelist(db, area_id="1")
assert body["body"]["total"] == db_total

db_rows = fetch_whitelist_page(db, area_id="1", page_no=1, page_size=100)
assert_whitelist_matches(api_items, db_rows)
```

### 删除 / 新增用例：默认做全表数量前后比对

单接口删除、新增（例如导入确认）用例，默认在操作前后各查一次业务表的启用记录数：

```python
before = count_active_whitelist(db)
# 调用删除或新增接口
after = count_active_whitelist(db)

assert after == before - 1   # 删除 1 条
assert after == before + n   # 新增 n 条
```

要求：

- 前后查询口径一致：同一张表、同一个状态条件（例如 `status=1`）
- 断言信息带出前后数量，失败时能直接定位
- 非法入参、未登录、SQL 注入等“不应改动数据”的场景，断言 `after == before`
- 流程用例如果已经声明 DB 查询次数预算（例如只允许查 2 次），按预算执行，不强制每次操作前后都查

参考实现：`fixtures/quote_db_helpers.py` 的 `count_active_whitelist()`。

### 用例矩阵维护（强制）

项目根目录维护 `CASE_MATRIX.md`，按「端 → 模块 → 接口 → 用例 → 传参 → 断言」记录所有接口用例。

每次新增、修改、删除用例，必须在同一次提交里同步更新 `CASE_MATRIX.md`：

- 新增用例：新增对应表格行
- 修改传参：更新「传参」列
- 修改断言：更新「断言」列
- 删除用例：删除对应表格行
- 开关、标记变化：更新「执行条件」列
- 更新时间：更新文件顶部日期

要求：

- 「传参」写实际 key/value，不写“见代码”
- 「断言」写实际校验点，不写“校验正确”
- 表格是用例清单的唯一事实源；代码与表格不一致时，先改表格再改代码
- 不允许只改代码不改矩阵

## 6. 数据库映射

先查清表，再写 SQL：

1. `SHOW TABLES` 找候选表
2. `DESCRIBE <table>` 看字段
3. `COUNT(*)` 和接口 `total` 对一下，确认过滤条件
4. 取样一条接口数据和数据库记录，确认字段对应

白名单样例：

```sql
SELECT id, area_id, item_no, item_name,
       category_code, category_name, line_code, line_name
FROM non_win_item_whitelist
WHERE area_id = %s AND status = 1
ORDER BY id ASC
LIMIT %s OFFSET %s
```

字段转换要显式处理：

- `categoryName`：接口可能返回映射后的编码，只比名称部分。
- `lineName`：接口返回 `line_code-line_name`，数据库分开存，拼接后比。
- 数据库没有的字段（如 `areaName`）：明确跳过，不要假装比对。

## 7. 编写契约 JSON

一个模块一个 JSON：

```text
contracts/pc/<module>.json
```

每条接口写：

- `method`
- `base_url_env`：`pc.modules.<module>.base_url`
- `path`
- `query`
- `body`
- `response`：成功码、消息、数据路径

动态字段用 `$regex` / `$type` / `$ignore`，不要写死 token、签名、时间戳。

## 8. 运行和调试

```powershell
python -m pytest cases/pc/<module>/test_xxx.py -s -v
```

看：

- 控制台实时日志
- `logs/api-test.log`：请求、响应、SQL、SQL 结果
- `logs/failures/*.json`：HTTP 失败请求
- Allure：请求/响应附件

SQL 只打印语句时，把 `logging.level` 调成 `DEBUG` 可以看到参数和结果行。

## 8.5 响应时间断言

所有接口用例都必须添加响应时间断言，标准见
[../response-time-assertion/SKILL.md](../response-time-assertion/SKILL.md)。

核心规则：

| 分类 | 理想值 | 绝对上限 |
|---|---:|---:|
| READ_DETAIL 单条/明细 | 1000ms | 3000ms |
| READ_LIST 列表/分页 | 2000ms | 5000ms |
| READ_REPORT 复杂报表/聚合 | 5000ms | 10000ms |
| 写-修改/删除 | 1000ms | 3000ms |
| 写-普通新增 | 1500ms | 3000ms |
| 写-核心交易 | 1000ms | 3000ms |
| 写-批量操作 | 2000ms | 5000ms |
| 异步接口触发（taskId） | 200ms | 200ms |

判断：

- 超过绝对上限：直接失败
- 超过理想值但未超上限：WARN 日志，不阻断
- 深度分页、冷启动：传 `multiplier` 和 `scenario`，不要直接改全局阈值

## 9. 验收清单

- [ ] 模块名在 cases/interface/config/contracts 四处一致
- [ ] 模块 `base_url` 独立配置
- [ ] 登录复用公共 fixture，没有重复登录代码
- [ ] Interface 只封装调用，不写断言
- [ ] 列表用例比对数据库 `total`
- [ ] 精准搜索用例逐条比对数据库字段
- [ ] 字段转换（拼接、编码映射、缺失字段）有明确处理
- [ ] 契约 JSON 已添加，`base_url_env` 正确
- [ ] 已按接口分类添加响应时间断言（见 `response-time-assertion` skill）
- [ ] 用例能真实跑通，日志能看到请求和 SQL
- [ ] 必要注释已写，简单代码不堆注释

## 10. 常见坑

| 现象 | 原因 | 处理 |
|---|---|---|
| 401 Token 无效 | 请求打到了错误模块域名 | 检查 `pc.modules.<module>.base_url` |
| 返回 HTML 登录页 | 缺少 Cookie 或鉴权头 | 检查 `pc.auth` 和 Cookie 注入 |
| `rsCode` 不是 00000000 | 业务失败或鉴权失败 | 先看响应体，再看登录态 |
| 接口 `total` 和 DB 对不上 | 过滤条件不对 | 确认 `status`、`area_id` 等条件 |
| 分类名对不上 | 接口编码经过映射 | 只比名称部分，或确认映射规则 |
| 条线名对不上 | 接口拼接了 code-name | 数据库 `line_code + "-" + line_name` 后再比 |
| SQL 看不到结果 | 日志级别是 INFO | 改 `logging.level: DEBUG` |
| 响应耗时偶发超限 | 冷启动或深度分页 | 用 `multiplier` + `scenario`，不要直接放宽全局阈值 |
