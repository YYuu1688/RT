# 接口用例矩阵

> 单一事实源：按「端 → 模块 → 接口 → 用例 → 传参 → 断言」记录所有接口用例。
> 每次新增、修改、删除用例，必须在同一次提交里同步更新本文件。
> 维护规则见 `skills/module-interface-case-authoring/SKILL.md` 的「用例矩阵维护」。

更新时间：2026-12-22

## 最近运行结果

2026-12-09，`pytest cases/pc/fresh_produce_supplier_quotation/api -q`：

```text
105 passed
```

- 用例构成：删除 22 个、导入确认 21 个、导入预览 29 个、查询 32 个、模板 1 个
- 查询覆盖列表、分页、空结果、软删过滤、入参校验、未登录、SQL 注入
- 导入预览的异常文件只断言不导入内容、不写库，不校验状态码和文案
- 导入确认已移除「区域与货号不匹配」用例（后端行为待重新确认）
- 非关键字段（verStatus/verResult/lineNo）不单独建用例

2026-12-14，`pytest cases/pc/wms -q`：

```text
2 passed, 1 skipped
```

- WMS 项目：PC 登录、查询出库订单商品信息通过；出库订单流程默认关闭（`write_api.wms_outbound_create.enabled=false`）

2026-12-22，`pytest cases/pc/wms/flow/test_outbound_order_create.py -q`（临时开启 `write_api.wms_outbound_create.enabled=true`）：

```text
1 passed in 79.67s
```

- 订单 `200000332`：查询商品 → 创建订单 `status=1` → 轮询生成 `source_no` → 审核 `status=2` → Flygear CAS 登录并触发 Job `15238`（统配预占库存）→ `status=3`、`alloc_status=3`、`allocated_qty=10`、`short_qty=0`
- 订单 `200000333`（2026-12-22 复跑，调整 Job 后断言）：`status=3`、`alloc_status=3`、`allocated_qty=10`、`short_qty=0`、`ob_order_detail_reserve` 1 条 `reserve_qty=10`；1 passed in 199.68s
- 订单 `200000334`（2026-12-22 补充 `reserve_status` 断言后复跑）：`ob_order_detail_reserve` 2 条（`stock_id=665` 预占 1、`stock_id=679` 预占 9），`reserve_status` 均为 1、合计 `reserve_qty=10`；1 passed in 109.37s
- Flygear 登录的一次性 `execution` 由 GET 登录页自动提取，`JSESSIONID/TGC` 由 Session 自动维护；请求日志中密码已脱敏为 `***`

## 图例

- 端：PC / PDA / WMS
- 耗时分类：`READ_LIST`、`READ_DETAIL`、`WRITE_CREATE`、`WRITE_UPDATE`、`WRITE_BATCH`、`WRITE_CORE`
- 执行条件：pytest 标记、配置开关、前置数据要求

---

## PC

### 1. PC 登录

模块：PC 公共登录  
接口：`POST /openapi/ssoLogin`  
文件：`cases/pc/test_login.py`

| 用例 | 传参 | 断言 | 执行条件 |
|---|---|---|---|
| `TestPcLogin.test_PC登录` | `pc.login.payload`：`userId`、`areaCode`、`pwd`、`type`（本地 `config/config.yaml`） | HTTP 200；耗时 `WRITE_CORE`；业务码 200；响应能取到 token 且非空 | `smoke` |

---

### 2. 生鲜厂商报价系统（fresh_produce_supplier_quotation）

#### 2.1 查询白名单 `queryList`

接口：`POST /portal/quote/whitelist/queryList`  
文件：`cases/pc/fresh_produce_supplier_quotation/api/test_query_list.py`

| 用例 | 传参 | 断言 | 执行条件 |
|---|---|---|---|
| `test_查询白名单列表` | 动态分页区域，`pageNo=1,pageSize=100` | 200；`READ_LIST`；成功契约；`pageNo/pageSize` 回显；`total` == DB；`list` 非空且 `areaId` 一致 | `smoke` |
| `test_按商品编码查询白名单_数据库一致性` | 动态启用区域+货号，`pageNo=1,pageSize=100` | `total` == DB 条件计数；`list` 与 DB 逐条比对 `id/areaId/itemNo/itemName/categoryName/lineName` | `smoke` |
| `test_查询白名单分页` | 同一区域，`pageSize=10`；第 1 页、第 2 页、最后一页、超过最后一页 | `total` 每页一致；第 1/2 页无重复且 id 升序；最后一页条数正确；超过最后一页 `list=[]` | — |
| `test_查询白名单正常分页大小` | `pageSize=10/20/100` | `total` == DB；`pageNo/pageSize` 回显；`list` 长度 == min(pageSize, total) | — |
| `test_查询白名单空结果_货号不存在` | 区域 + `itemNo=999999999` | `total=0`、`list=[]` | — |
| `test_查询白名单空结果_跨区域货号` | fixture 动态找「区域 A + 只属于区域 B 的货号」 | `total=0`、`list=[]`；找不到数据跳过 | — |
| `test_查询白名单不返回软删记录` | `status=9` 的区域+货号 | `total=0`、`list=[]` | — |
| `test_查询白名单非法区域` | `areaId=999/0/-1/空串` | 200 成功；`total=0`；`list=[]`；分页回显 | — |
| `test_查询白名单分页参数校验` | `pageNo/pageSize=0/-1/1.5/"1"/0/-1/10000` | `total` == DB；`pageNo/pageSize` 按实际回显；`list` 长度符合 | — |
| `test_查询白名单请求体非对象` | 无 body / null / 数组 / 字符串 / 数字 | HTTP 400；不能 500 | — |
| `test_查询白名单额外字段` | 正常 body + `fakeField` | 200 成功；`total` == DB；未知字段被忽略 | — |
| `test_查询白名单货号为空` | `itemNo=""` / `"   "` | 过滤被忽略；`total` == 区域 DB；`list` 正常 | — |
| `test_查询白名单货号类型` | `itemNo=int` | 数字类型可查询，返回记录 `itemNo` 与货号一致 | — |
| `test_查询白名单SQL注入` | `itemNo/areaId` 注入字符串 | 200 成功；`total=0`；无 500 | — |
| `test_未登录查询白名单` | 无鉴权客户端 | 200 登录页 HTML 或 401/403 | — |

> 查询是只读接口，所有用例都断言执行前后白名单启用数不变。

#### 2.2 下载模板 `getTemplate`

接口：`GET /portal/quote/whitelist/getTemplate`  
文件：`cases/pc/fresh_produce_supplier_quotation/api/test_get_template.py`

| 用例 | 传参 | 断言 | 执行条件 |
|---|---|---|---|
| `test_下载白名单模板` | 无 | 接口 HTTP 200；`READ_DETAIL`；`rsCode/msg` 成功；返回地址以 `.xlsx` 结尾；文件下载 HTTP 200；`READ_DETAIL`；Content-Type 为 xlsx；`Sheet1` 存在；表头为 `区域/货号`；保存到 `logs/downloads/whitelist_template.xlsx` | 无 |

#### 2.3 导入预览 `importPreview`

接口：`POST /portal/quote/whitelist/importPreview`（multipart）  
文件：`cases/pc/fresh_produce_supplier_quotation/api/test_import_preview.py`

| 用例 | 传参 | 断言 | 执行条件 |
|---|---|---|---|
| `test_导入预览_单行有效` | 从 `items` 动态取 1 行；区域/货号写数字单元格 | 200；`WRITE_CREATE`；`total=1`；`lineNo=2`；`areaId/areaName/itemNo` 回显；`verStatus=1`；`verResult="通过, 待导入"`；DB 不变 | 无 |
| `test_导入预览_多行有效` | 动态取 2 行 | `total=2`；`lineNo` 2/3；每行字段正确；DB 不变 | 无 |
| `test_导入预览_固定文件回归` | `whitelist_import.xlsx` | `total=3`；`itemNo` 为 `141285/1923803/12780`；`areaName` 映射；`verStatus=1`；`verResult` 正确；DB 不变 | 无 |
| `test_导入预览_不支持的文件格式` | `.xls` / `.txt` / `.csv` | 200 + `rtmart-quote-portal-030301`；msg 含 `xlsx`；DB 不变 | 无 |
| `test_导入预览_无后缀` | 无后缀文件 | 同上 | 无 |
| `test_导入预览_空文件` | 0 字节 xlsx | 允许 200/400/413/500；耗时 ≤3000ms；成功时 `total=0`；业务错误码 030301；DB 不变 | 绿 |
| `test_导入预览_损坏的xlsx` | 1.5MB 非 xlsx 内容 | 允许 200/400/413/500；耗时 ≤3000ms；成功时 `total=0`；业务错误码 030301；DB 不变 | 绿 |
| `test_导入预览_超过1MB_有效xlsx` | 900 行有效 xlsx，>1MB | 允许 200/400/413/500；耗时 ≤3000ms；成功时 `total=0`；业务错误码 030301；DB 不变 | 本地执行；Jenkins 暂跳过（后端已返回 900 条预览，行为待确认） |
| `test_导入预览_只有表头` | 表头无数据 | 200 + 030301；msg 含“可导入”；DB 不变 | 无 |
| `test_导入预览_表头缺失` | 只有区域列 | `total=1`；`itemNo=null`；`verStatus=0`；`verResult` 含“货号” | 无 |
| `test_导入预览_表头名称错误` | 表头“商品编码” | 按列位置解析；`itemNo` 正确；`verStatus=1` | 无 |
| `test_导入预览_额外列` | 第三列备注 | 忽略；`total=1`；`itemNo` 正确 | 无 |
| `test_导入预览_表头顺序交换` | 货号/区域互换 | 按列位置解析；`areaId=货号值`、`itemNo=区域值`；`verStatus=0` | 无 |
| `test_导入预览_区域文本` | 区域单元格“华北” | `areaId=null`；`verStatus=0`；`verResult` 含“区域” | 无 |
| `test_导入预览_非法区域` | `areaId=999` | `areaId="999"`；`verStatus=0`；`verResult` 含“权限” | 无 |
| `test_导入预览_货号不存在` | `itemNo=999999999` | `verStatus=0`；`verResult` 含“货号不存在” | 无 |
| `test_导入预览_重复行` | 同一行两次 | `total=2`；第一行通过；第二行 `verStatus=0` 且含“重复” | 无 |
| `test_导入预览_空行` | 有效 / 空行 / 有效 | `total=2`；`lineNo` 2/4；第二行“重复” | 无 |
| `test_导入预览_混合行` | 有效 + 非法区域 | `total=2`；第一行 1，第二行 0 | 无 |
| `test_导入预览_SQL注入货号` | 货号注入字符串 | `itemNo=null`；`verStatus=0`；`verResult` 含“货号” | 无 |
| `test_导入预览_文件名边界` | `../../evil.xlsx`、`a..b.xlsx`、300 字符、`FILE.XLSX`、中文、双后缀 | 均 200 成功；DB 不变；文件名未做限制 | 无 |
| `test_未登录导入预览` | 无鉴权客户端 | 200 登录页 HTML 或 401/403；DB 不变 | 无 |

> 导入预览是只读接口，所有用例都断言执行前后白名单启用数不变。

#### 2.4 导入确认 `importConfirm`

接口：`POST /portal/quote/whitelist/importConfirm`  
文件：`cases/pc/fresh_produce_supplier_quotation/api/test_import_confirm.py`

| 用例 | 传参 | 断言 | 执行条件 |
|---|---|---|---|
| `test_导入白名单确认_正常导入` | 参数化 4 组单条 payload：华东 `4267689`、华北 `203149`、东北 `844771`、华南 `1001141`；payload 为 `{"lineNo":2,"areaId":"<区域>","areaName":"<区域名>","itemNo":"<货号>","verStatus":1,"verResult":"通过, 待导入"}`；华中暂无数据不覆盖 | HTTP 200；`WRITE_BATCH`；成功契约；`body.total=1`；`body.list[0]` 的 `lineNo/areaId/itemNo` 回显正确；`verResult="导入成功"`；导入前目标 0 行、导入后 1 行；全表/区域启用数 +1；新行 `status=1`；`item_name/category_code/category_name/line_code/line_name` 与 `items` 主数据一致；不校验 `verStatus`、id、`create_id/update_id`、时间字段 | `write_api.import_confirm.enabled=true`；`smoke`、`write_api`、`destructive_write_api`；fixture 先快照并清空目标，结束后按快照恢复 |

其他导入确认用例（均受 `write_api.import_confirm.enabled` 控制）：

| 用例 | 传参 | 断言/预期 | 状态 |
|---|---|---|---|
| `test_导入入参结构校验` | 不传 body / 裸 `null` / `[]` / `[null]` | 400；或 200 + `rtmart-quote-portal-030301`、`body=null`；执行前后启用数不变 | 绿 |
| `test_导入条目带额外字段` | 正常条目 + `"fakeField":"fakeValue"` | 200 成功；目标 1 行；启用数 +1 | 绿 |
| `test_导入条目类型宽松` | itemNo 传 int / areaId 传 int | 200 成功；目标 1 行；启用数 +1；记录当前宽松行为 | 绿 |
| `test_导入缺货号或区域` | 去掉 `itemNo` / `areaId` | 200；条目 `verStatus=0`、`verResult` 含“不存在”；不写库 | 绿 |
| `test_导入货号不存在` | itemNo=`999999999` | 200；条目 `verStatus=0`、`verResult` 含“不存在”；不写库 | 绿 |
| `test_导入非法区域` | areaId=`999` | 200；条目 `verStatus=0`、`verResult` 含“区域/权限”；不写库 | 绿 |
| `test_导入同批重复货号` | 同一条货号出现两次 | 200；第一条成功、第二条“已存在”；只落 1 行；启用数 +1 | 绿 |
| `test_导入幂等重复导入` | 同一 payload 连续两次 | 第二次“已存在”；只落 1 行；启用数 +1 | 绿 |
| `test_导入并发幂等` | 两线程同时导入同一 payload | 两个都 200；只落 1 行；启用数 +1 | 绿 |
| `test_导入区域隔离` | 导入区域 1 的目标 | 区域 2 启用数不变；区域 1 其他货号状态不变 | 绿 |
| `test_未登录导入` | 无鉴权客户端 | 200 登录页 HTML 或 401/403；不写库；启用数不变 | 绿 |
| `test_导入SQL注入货号` | itemNo=`4267689' OR '1'='1` | 200；条目 `verStatus=0`、含“不存在”；不写库 | 绿 |

#### 2.5 删除 `delete`

接口：`POST /portal/quote/whitelist/delete`  
文件：`cases/pc/fresh_produce_supplier_quotation/api/test_delete.py`  
说明：请求体是 id 数组；删除为软删（`status` 1 → 9）；用例不设配置开关，默认执行。

| 用例 | 传参 | 断言 | 执行条件 |
|---|---|---|---|
| `test_删除白名单_软删` | `[id]`（华东 3505095） | HTTP 200；`WRITE_UPDATE`；成功契约；`body=true`；全表启用数 -1；区域列表 `total` -1；DB 最新记录 `status=9` 或物理删除无记录 | `write_api`、`destructive_write_api` |
| `test_删除后审计字段变化` | `[id]` | HTTP 200；`WRITE_UPDATE`；`status=9`；`create_time` 不变；`update_time` 更新；全表启用数 -1 | 同上 |
| `test_删除后跨区域同货号不受影响` | `[delete_id]`（动态选择跨区域同货号） | 被删记录 `status=9`；另一区域同货号仍可查且 `status=1`；全表启用数 -1 | 同上 |
| `test_批量删除包含不存在的id` | `[valid_id, 999999999]` | HTTP 200；成功契约；存在的记录 `status=9`；不存在的 id 被忽略；全表启用数 -1 | 同上 |
| `test_并发删除同一条记录` | 两个并发请求各传 `[id]` | 两个请求 HTTP 200；至少一次业务成功；最终 `status=9`；全表启用数 -1 | 同上 |
| `test_删除不存在的数据` | `[999999999]` | HTTP 200；业务码 `rtmart-quote-portal-030301`；`body=null`；全表启用数不变 | 同上 |
| `test_删除入参校验` | 11 个子用例，见下表 | 见下表；每个子用例执行前后全表启用数不变 | 同上 |
| `test_删除虚假查询参数` | `[id]` + query `?fakeParam=fakeValue` | HTTP 200；成功契约；未知 query 参数被忽略，正常删除；`status=9`；全表启用数 -1 | 同上 |
| `test_删除SQL注入` | `["152 OR 1=1"]`、`["152' OR '1'='1"]`、`["152; DROP TABLE non_win_item_whitelist; --"]` | HTTP 400；全表启用数不变；表结构正常 | 同上 |
| `test_未登录删除` | 无鉴权客户端传 `[id]` | HTTP 200 返回 SSO 登录页 HTML 或 401/403；不返回业务成功；目标记录 `status=1`；全表启用数不变 | 同上 |

**入参校验子表：**

| 子用例 | 入参 | 期望结果 |
|---|---|---|
| `no_body` | 不传 body | HTTP 400 |
| `missing_param` | `[]` | HTTP 200 + `rtmart-quote-portal-030301`，`body=null` |
| `missing_value` | `[null]` | HTTP 200 + `rtmart-quote-portal-030301`，`body=null` |
| `fake_body_param` | `[{"id":1,"fake":"fakeValue"}]` | HTTP 400 |
| `null_body` | 裸 `null` | HTTP 400 |
| `object_body` | `{}` | HTTP 400 |
| `string_body` | `"abc"` | HTTP 400 |
| `number_body` | `123` | HTTP 400 |
| `non_numeric_id` | `["abc"]` | HTTP 400 |
| `negative_id` | `[-1]` | HTTP 200 + `rtmart-quote-portal-030301` |
| `zero_id` | `[0]` | HTTP 200 + `rtmart-quote-portal-030301` |

#### 2.6 流程：删除 → 导入 → 查询

接口链路：`POST /portal/quote/whitelist/delete` → `importPreview` → `importConfirm`  
文件：`cases/pc/fresh_produce_supplier_quotation/flow/test_delete_import_query.py`

| 用例 | 传参 | 断言 | 执行条件 |
|---|---|---|---|
| `test_有数据_删除后导入再查询` | 华东（`area_id=1`）+ `3505095`；导入文件 `data/pc/fresh_produce_supplier_quotation/whitelist_flow_import.xlsx`；删除 `[id]`；查询 `{"areaId":"1","itemNo":"3505095"}`；确认导入传预览结果 | 每个接口 HTTP 200 + 对应耗时分类 + 成功契约；删除后查询 `total=0`、`list=[]`；DB 最新记录 `status=9`；预览 1 行且 `areaId/itemNo/verStatus=1/verResult` 正确；确认导入成功；导入后查询能定位到记录且 `itemName` 非空；DB 最新记录 `status=1`，名称/分类/条线与 `items` 主数据一致；查库次数 2 | `write_api.whitelist_flow.enabled=true`；`flow`、`write_api`、`destructive_write_api` |

---

## WMS（PC）

### 1. WMS PC 登录

接口：`POST /api/v1/sso/login/web`  
文件：`cases/pc/wms/test_login.py`

| 用例 | 传参 | 断言 | 执行条件 |
|---|---|---|---|
| `TestWmsLogin.test_WMS登录` | `wms.login.payload`：`username=13800000001`、`password=<md5>` | HTTP 200；`WRITE_CORE`；`code=200`、`message=操作成功`；`data.accessToken`、`data.refreshToken` 非空；`userInfo.username` 与入参一致 | `smoke` |

### 2. 查询出库订单商品信息

接口：`GET /api/dc/outbound/order/goods/{goodsCode}`  
文件：`cases/pc/wms/api/test_outbound_order_goods.py`

| 用例 | 传参 | 断言 | 执行条件 |
|---|---|---|---|
| `TestOutboundOrderGoods.test_查询出库订单商品信息` | `goodsCode=RTW914408`；鉴权 `Authorization: Bearer <accessToken>` | HTTP 200；`READ_DETAIL`；`code=200`、`message=操作成功`；`data.goodsCode=RTW914408`；`goodsName` 非空；`specs` 非空且字段完整；与 `rt_e_wms_common.base_goods` / `base_goods_spec` 比对 `goods_code/goods_name/temp_layer/goods_class/receive_unit`、`pack_spec/measurement_unit/is_du`（`packNum` 与 `pack_num` 不一致，暂不比对） | `smoke` |

### 3. 流程：查询商品 → 创建出库订单 → 审核出库订单 → 触发统配预占库存 Job

接口链路：`GET /api/dc/outbound/order/goods/{goodsCode}` → `POST /api/dc/outbound/order/create` → `POST /api/dc/outbound/order/audit/{orderNo}` → Flygear `POST /jobinfo/trigger`（`id=15238`）  
文件：`cases/pc/wms/flow/test_outbound_order_create.py`

| 用例 | 传参 | 断言 | 执行条件 |
|---|---|---|---|
| `TestOutboundOrderCreateFlow.test_查询商品后创建出库订单` | 前置：DB 实时查 `base_area` 中 `function_type=2`（分拣区）的 `id` 集合；`POST /api/v1/inventory/dc/stock/getStockData`，`goodsCode=RTW914408`、其余筛选为空、`pageSize=100`、`currentPage` 分页；库存不足时按选中的分拣区未来效期库存记录动态构造并调用 `POST /api/dc/inv/adjust/create`（`adjustType=1`、`adjustDirection=1`、`adjustReason=""`、`items=[stockId/locationCode/whseId/whseName/areaId/areaName/containerCode/innerContainerCode/goodsCode/goodsName/goodsSpec/goodsUnit/uom/supplierCode/supplierName/batchNo/batchId/mfgDate/expDate/ownerCode/ownerName/adjustQty=100/adjustPackQty 按规格换算]`）后重查；再查 `RTW914408` 商品信息；payload：`storeCode=1001`、`workMode=1`、`deliveryDate=今天`、`expiryDate=今天+5`、`ownerCode=8888`、`details=[goodsCode=RTW914408、goodsSpec/measureUnit 取商品接口真实值、tempLayer、goodsClass、goodsUnit=receiveUnit、planQty=10]`；Flygear 登录 `flygear.login`（CAS 登录页 `GET` 解析 `execution` → `POST username/password/execution`）；触发参数 `id=15238`（统配预占库存）、`executorParam=`、`addressList=` | 前置库存查询每页 HTTP 200 + `READ_LIST` + 成功契约；按 `function_type=2` 的 `areaId` 过滤库存，断言存在 `expDate > 明天`、`availableQty > 1` 的库存记录（不是按 `area_name=分拣`）；库存不足时调用库存调整接口断言 HTTP 200 + `WRITE_CREATE` + 成功契约，重查后必须满足库存条件；商品查询 HTTP 200 + `code=200`，且 `tempLayer`、`goodsClass` 非空（为空直接断言失败）；创建订单 HTTP 200；`WRITE_CREATE`；`code=200`、`message=操作成功`；返回订单号非空；DB（按 dcCode 映射库）：`ob_order_main` 的 `dc_code/store_code/owner_code/work_mode/delivery_date/expiry_date/remark/status=1`，`ob_order_detail` 明细字段与 payload 一致，订单数 +1，`ob_order_detail` 数量也 +1；随后轮询 `source_no`（总时长 5 分钟、每 15 秒一次），有值则通过，`status=6` 时 skip 并在原因中标明订单号，超时为空则失败；`source_no` 有值后调用 `POST /api/dc/outbound/order/audit/{orderNo}`，断言 HTTP 200 + 成功契约，DB 订单 `status=2`；Flygear 登录最终跳转回 `flygear.beta1.fn` 业务页；触发 Job 只断言 HTTP 200 + `WRITE_UPDATE` + `code=200`（具体结果看 DB）；轮询 DB（最长 120 秒、每 3 秒）断言 `ob_order_main.status` 为 `3` 或 `4`、`ob_order_detail.alloc_status=3`、`allocated_qty=plan_qty`（动态取计划数量）、`short_qty=0`；`ob_order_detail_reserve` 有预占记录且 `SUM(reserve_qty)=plan_qty`（不断言记录条数，允许同一订单多库存点拆多条），`reserve_status` 只能为 `1`（预占）或 `2`（已生成波次） | `write_api.wms_outbound_create.enabled=true`；`flow`、`write_api`、`destructive_write_api` |

> 该用例先调查询接口再调创建接口，属于流程测试；会写入真实出库单并触发真实 Job，没有清理接口，默认关闭。  
> dcCode 与配送中心库映射：`8105 -> rt_e_wms_01`，`8106 -> rt_e_wms_02`（当前账号固定使用 8106；`wms.login.switch_dc_code="8106"` 时登录后会自动调用 `/api/v1/sso/switch` 切到 8106）。  
> Flygear Job 映射：`15238 -> 统配预占库存`（代码常量 `JOB_NAME_BY_ID` 与 `environments.<env>.flygear.jobs` 同时维护）；登录 `execution` 每次由登录页动态提取，`JSESSIONID`/`TGC` 由同一个 `requests.Session` 自动维护。  
> `ob_order_detail_reserve.reserve_status` 枚举：`1=预占`、`2=已生成波次`、`3=部分释放`、`4=全部释放(占用=拣货+释放量)`、`5=待释放`；触发 15238 后为 1，波次 Job 15239 执行后变为 2。

---

## PDA

### 1. 查询库位列表

模块：PDA  
接口：`POST /app/unified/forwarding/hdOffQryPositionList`  
文件：`cases/pda/test_position.py`

| 用例 | 传参 | 断言 | 执行条件 |
|---|---|---|---|
| `TestPdaPosition.test_查询库位列表` | body：`appVersionNo=7.9.11`、`data.storeNo=1001`、`deviceId=25073M00F8`、`ipAddr=10.211.242.50`、`osType=1`、`storeId=1001`、`token=<pda.token>`、`viewSize=480x728`、`warehouseNo=10`；query：`signature`、`idempotent`（`config/config.yaml` 的 `pda.*`） | HTTP 200；`READ_LIST`；`errorCode=0`；`success=true`；库位列表非空；列表项结构符合约定 | `smoke`；当前静态 token 已过期，Jenkins 暂不执行 `cases/pda` |

---

## 测试数据与文件

| 文件 | 内容 | 使用方 |
|---|---|---|
| `data/pc/fresh_produce_supplier_quotation/whitelist_import.xlsx` | 华北 `141285、1923803、12780` 三行 | 导入预览 |
| `data/pc/fresh_produce_supplier_quotation/whitelist_flow_import.xlsx` | 华东 `3505095` 单行 | 删除、流程、删除 fixture 造数 |
| `data/pc/fresh_produce_supplier_quotation/whitelist_import.yaml` | 生成 `whitelist_import.xlsx` 的数据源 | `scripts/generate_whitelist_import.py` |
| `config/areas.yaml` | 区域编码映射：`1=华东、2=华北、3=东北、4=华中、5=华南` | 区域名称断言 |

---

## 维护检查清单

新增或修改用例时，逐项确认：

- [ ] 本文件对应行已更新
- [ ] 「传参」列写的是实际 key/value，不是“见代码”
- [ ] 「断言」列写的是实际校验点，不是“校验正确”
- [ ] 新增/删除用例时，表格行同步新增/删除
- [ ] 配置开关、标记变化时，「执行条件」列同步更新
- [ ] 顶部「更新时间」已更新
