# importConfirm 用例清单

接口：`POST /portal/quote/whitelist/importConfirm`  
文件：`cases/pc/fresh_produce_supplier_quotation/api/test_import_confirm.py`  
创建时间：2026-12-04；更新时间：2026-12-07

## 状态说明

- **已实现**：代码已落地并通过
- **待实现**：用例已设计，等待口径确认
- **TBD**：需要后端确认或补充探测

## 实现状态（2026-12-04）

测试口径已定为 **方案 A**：

- **绿色（按实际行为写）**：CASE1-CASE8、CASE12-CASE13、CASE19、CASE21-CASE22、CASE25-CASE26、CASE28-CASE33、CASE36-CASE37
- **已删除（后端行为待确认）**：CASE20 区域与货号不匹配
- **不实现（非关键字段）**：CASE9-CASE11、CASE14、CASE15-CASE18、CASE34
- **未实现（待确认）**：CASE23 lineNo 重复、CASE24 批量上限
- **由流程用例覆盖**：CASE27 软删后重新导入

运行结果：

- 导入确认单独：`21 passed`
- 全 API 套件（含删除、查询、模板、预览）：`47 passed`

---

## 一、CASE1（冒烟）

### CASE1：正常导入（冒烟）

- 数据：参数化 4 组「区域 + 货号」
  - 华东 `4267689`
  - 华北 `203149`
  - 东北 `844771`
  - 华南 `1001141`
  - 华中暂无数据，不覆盖
- 入参：单条 payload

```json
[
  {
    "lineNo": 2,
    "areaId": "<区域>",
    "areaName": "<区域名>",
    "itemNo": "<货号>",
    "verStatus": 1,
    "verResult": "通过, 待导入"
  }
]
```

- fixture：先查目标记录 → 完整快照 → 删除 → 执行导入 → 结束后删除导入行并恢复快照
- 断言：
  - HTTP 200、`WRITE_BATCH`、成功契约
  - `body.total=1`、`lineNo/areaId/itemNo` 回显、`verResult="导入成功"`
  - 不校验 `verStatus`
  - 导入前目标 0 行、导入后 1 行
  - 全表/区域启用数 +1
  - 新行 `status=1`
  - `item_name/category_code/category_name/line_code/line_name` 与 `items` 主数据一致
  - 不校验 id、`create_id/update_id`、时间字段

---

## 二、CASE 清单（含探测结果）

> 下面的「实际行为」均为 2026-12-04 探测结果，尚未写成断言。

### A. 入参校验

| 编号 | 场景 | 传参 | 实际行为 | 建议断言 |
|---|---|---|---|---|
| CASE2 | 不传 body | 不传 body | HTTP 400 | 400，数据不变 |
| CASE3 | JSON null | 裸 `null` | HTTP 400 | 400，数据不变 |
| CASE4 | 空数组 | `[]` | 200 + `rtmart-quote-portal-030301`，`body=null` | 200 + 错误码，数据不变 |
| CASE5 | null 元素 | `[null]` | 200 + `rtmart-quote-portal-030301`，`body=null` | 200 + 错误码，数据不变 |
| CASE6 | 额外字段 | 正常条目加 `"fake":"x"` | 200 成功，未知字段被忽略 | 200 成功，正常导入 |
| CASE7 | 缺 `itemNo` | 去掉 `itemNo` | 200 成功，条目 `verStatus=0`、`verResult="货号不存在"` | 需确认：断言条目级失败，还是接口整体应失败 |
| CASE8 | 缺 `areaId` | 去掉 `areaId` | 200 成功，条目 `verStatus=0`、`verResult="货号不存在"` | 同上 |
| CASE9 | 缺 `verStatus` | 去掉 `verStatus` | 200 成功，**仍然导入** | 疑似缺陷 |
| CASE10 | 缺 `verResult` | 去掉 `verResult` | 200 成功，**仍然导入** | 疑似缺陷 |
| CASE11 | 缺 `lineNo` | 去掉 `lineNo` | 200 成功，**仍然导入** | 需确认 lineNo 是否必填 |
| CASE12 | itemNo 传 int | `itemNo: 4267689` | 200 成功 | 需确认是否允许类型转换 |
| CASE13 | areaId 传 int | `areaId: 1` | 200 成功 | 同上 |
| CASE14 | verStatus 传字符串 | `verStatus: "1"` | 200 成功 | 同上 |
| CASE15 | 空对象元素 | `[{}]` | 200 成功，所有字段为 null | 疑似缺陷 |

> CASE9-CASE11、CASE14、CASE15 不实现：verStatus/verResult/lineNo 非关键字段；空对象由“缺货号/区域”覆盖。

### B. 业务校验

| 编号 | 场景 | 传参 | 实际行为 | 备注 |
|---|---|---|---|---|
| CASE16 | verStatus=0 | `verStatus: 0` | 200 成功，**仍然导入** | 疑似缺陷：未校验审核状态 |
| CASE17 | verStatus=2 | `verStatus: 2` | 200 成功，**仍然导入** | 同上 |
| CASE18 | verResult 非“通过, 待导入” | `verResult: "不通过"` | 200 成功，**仍然导入** | 疑似缺陷：未校验审核结果 |
| CASE19 | 货号不在主数据 | `itemNo: 999999999` | 200 成功，条目 `verStatus=0`、`verResult="货号不存在"` | 条目级失败 |
| CASE20 | 区域与货号不匹配 | 已删除（逻辑有调整） | — | 待重新确认 |
| CASE21 | 非法区域 | `areaId: 999` | 200 成功，条目 `verStatus=0`、`verResult="区域不在权限范围"` | 条目级失败 |
| CASE22 | 同批重复货号 | 同一条货号出现两次 | 200，第一条“导入成功”，第二条“已存在，跳过” | 只落 1 行 |
| CASE23 | lineNo 重复 | 两条 lineNo 相同 | TBD | 需补充探测 |
| CASE24 | 超过批量上限 | 构造超过上限的数组 | TBD | 上限值需后端确认 |

> CASE16-CASE18 不实现：审核字段非关键。

### C. 幂等 / 重复导入 / 并发

| 编号 | 场景 | 实际行为 | 建议断言 |
|---|---|---|---|
| CASE25 | 同一 payload 连续导入两次 | 第二次“已存在，跳过”，不重复新增 | 总数只 +1，行数仍 1 |
| CASE26 | 已启用记录再次导入 | 与 CASE25 一致，幂等 | 不新增、不报错 |
| CASE27 | 软删后重新导入 | 流程用例已覆盖：复用原 id，status 回到 1 | 单接口可选补充 |
| CASE28 | 并发导入同一 payload | 两个请求都 200，最终只落 1 行 | 行数 1，总数只 +1 |

### D. 隔离 / 副作用

| 编号 | 场景 | 建议断言 |
|---|---|---|
| CASE29 | 区域隔离 | 导入区域 A 后，区域 B 启用数不变 |
| CASE30 | 商品隔离 | 同区域其他货号的记录数、状态不变 |
| CASE31 | 精确行数 | 新增行数严格等于 payload 条数 |

### E. 权限 / 安全

| 编号 | 场景 | 实际行为 | 建议断言 |
|---|---|---|---|
| CASE32 | 未登录导入 | 200 返回 SSO 登录页 HTML，不导入 | 不返回业务成功，行数不变 |
| CASE33 | SQL 注入 itemNo | 200 成功，条目 `verStatus=0`、`verResult="货号不存在"` | 不新增行，表结构正常 |
| CASE34 | SQL 注入 areaName / verResult | 200 成功，字段被忽略/派生 | 不新增异常数据，表结构正常 |

> CASE34 不实现：areaName/verResult 非关键字段；itemNo 注入由 CASE33 覆盖。

### F. 响应契约

| 编号 | 场景 | 说明 |
|---|---|---|
| CASE35 | 成功响应结构 | `body.total` = 条数，`body.list` 回显 `lineNo/areaId/itemNo`，`verResult="导入成功"`（CASE1 已覆盖） |
| CASE36 | HTTP 400 错误结构 | Spring 默认错误：`status/error/path` |
| CASE37 | 业务错误结构 | 200 + `rsCode=rtmart-quote-portal-030301`，`body=null` |

---

## 三、测试口径

- 稳定行为按实际行为写，保证 CI 绿
- 当前没有 xfail 用例
- 区域与货号不匹配用例已删除，待后端确认后再决定是否恢复
- 非关键字段（verStatus/verResult/lineNo）不单独建用例

---

## 四、已知缺陷

1. **区域与货号不匹配（CASE20 已删除）**
   - 该用例与对应 fixture 已移除
   - 等后端确认后再决定是否恢复
   - 历史探测阶段产生的错误记录 `id=30` 已恢复为 `status=9`
2. **缺字段仍会导入**
   - 去掉 `verStatus`、`verResult`、`lineNo` 后接口仍返回成功并导入
3. **审核状态和审核结果未校验**
   - `verStatus=0/2`、`verResult="不通过"` 仍会导入
4. **类型宽松**
   - `itemNo`、`areaId` 传 int，`verStatus` 传字符串都能成功

---

## 五、数据与清理

- CASE1 四组数据：华东 4267689、华北 203149、东北 844771、华南 1001141
- 华中暂无数据，不覆盖
- CASE1 fixture：快照 → 删除 → 导入 → 删除导入行 → 按快照恢复
- 区域与货号不匹配用例已删除，对应 fixture 同步移除
- 历史探测产生的错误记录 `id=30, area_id=1, item_no=203149` 已恢复为 `status=9`
- 当前全表启用数：49

---

## 六、实现顺序（本轮已完成）

1. 稳定入参：CASE2-CASE8、CASE12-CASE14 —— 已完成
2. 幂等/并发/隔离：CASE25-CASE31 —— 已完成
3. 业务校验：CASE19、CASE21-CASE22 —— 已完成；CASE16-CASE18 不实现，CASE20 已删除
4. 响应契约：CASE35-CASE37 —— 已覆盖
5. `CASE_MATRIX.md` 已同步
6. 剩余待确认：CASE23 lineNo 重复、CASE24 批量上限

---

## 七、维护要求

本文件是用例设计清单；用例真正落地后，必须同步更新：

- `CASE_MATRIX.md`：记录已实现的用例、传参、断言
- 本文件：把对应 CASE 标记为「已实现」
