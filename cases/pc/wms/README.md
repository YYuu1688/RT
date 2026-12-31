# WMS

新项目 WMS 的 PC 端接口自动化用例。

## 环境

- 业务与登录域名：`http://rt-e-wms-web-server.beta1.fn`
- 配置节点：`environments.<env>.wms`
- 登录接口：`POST /api/v1/sso/login/web`
- 登录入参：`username` + MD5 形式的 `password`
- 鉴权方式：`Authorization: Bearer <accessToken>`

## 登录与客户端

| Fixture | 说明 |
|---|---|
| `wms_login_client` | WMS 登录客户端，不带 Authorization |
| `wms_token` | 调用 `/api/v1/sso/login/web` 获取 `data.accessToken` |
| `wms_client` | 已注入 `Authorization: Bearer <accessToken>` 的业务客户端 |

配置示例：

```yaml
wms:
  base_url: "http://rt-e-wms-web-server.beta1.fn"
  auth:
    header_name: "Authorization"
    value_prefix: "Bearer "
  login:
    base_url: "http://rt-e-wms-web-server.beta1.fn"
    path: "/api/v1/sso/login/web"
    payload:
      username: "13800000001"
      password: "<md5>"
    switch_dc_code: "8106"   # 登录后自动切换到 8106 配送中心
    code_field: "code"
    success_codes: [200]
    token_paths: ["data.accessToken"]
```

## 数据库

| 库 | 用途 | 表 |
|---|---|---|
| `rt_e_wms_common` | 商品主数据（查询接口） | `base_goods`、`base_goods_spec` |
| `rt_e_wms_01` | 配送中心库（dcCode=8105） | `ob_order_main`、`ob_order_detail`、`ob_order_detail_reserve` |
| `rt_e_wms_02` | 配送中心库（dcCode=8106，当前账号） | `ob_order_main`、`ob_order_detail`、`ob_order_detail_reserve` |

- token 里解析 `dcCode`，按 `wms.dc_db_mapping` 选择配送中心库
- 测试固定使用 8106 配送中心：`wms.login.switch_dc_code: "8106"`，登录后若 token 的 `dcCode` 不是 8106，`wms_token` fixture 会自动调用 `POST /api/v1/sso/switch`（`{"terminal":"dc","dcCode":"8106"}`）换取新 token
- fixture：`wms_common_db`、`wms_dc_code`、`wms_dc_db_name`、`wms_dc_db`
- 商品查询：接口字段与 `base_goods` / `base_goods_spec` 比对；接口 `packNum` 与 `base_goods_spec.pack_num` 不一致，暂不比对
- 出库订单流程前置条件：先调用 `POST /api/v1/inventory/dc/stock/getStockData` 分页查询商品 `RTW914408` 库存；分拣区每次按 `base_area.function_type=2` 实时查询（`1=存储区/2=分拣区/3=暂存区`，不是看 `area_name`），再判断是否存在 `areaId` 属于分拣区、`expDate > 明天`、`availableQty > 1` 的库存记录
- 库存不足时：从分拣区且效期晚于明天的库存记录中选一条（优先 `uom=1`、可用库存最大），按该记录字段动态构造入参并调用 `POST /api/dc/inv/adjust/create`（`adjustType=1`、`adjustDirection=1`、`adjustQty=100`，`adjustPackQty` 按规格箱规换算），然后重新查询库存并断言已满足条件
- 出库订单流程：`ob_order_main` / `ob_order_detail` 字段与入参一致、主表/明细表数量各 +1；创建成功后 `status=1`
- 创建后轮询 `source_no`：总时长 5 分钟、每 15 秒查一次；`status=6` 时 `pytest.skip` 并在 skip 原因中标明订单号；超时后 `source_no` 仍为空则断言失败
- 轮询完成后调用审核接口，断言 HTTP 200、成功契约，DB 订单 `status=2`
- 审核完成后手动触发调度平台 Job「统配预占库存」（`15238`），轮询 DB（最长 120 秒、每 3 秒）直到主表 `status=3` 或 `4`、明细 `alloc_status=3`；校验 `allocated_qty=plan_qty`（动态取订单计划数量，不写死）、`short_qty=0`；预占库存主表 `ob_order_detail_reserve` 不写死记录条数（多库存点可能拆多条），断言存在预占记录、`SUM(reserve_qty)=plan_qty`，且 `reserve_status` 为 `1`（预占）或 `2`（已生成波次，波次 Job 15239 先跑时）
- `ob_order_detail_reserve.reserve_status` 枚举：`1=预占`、`2=已生成波次`、`3=部分释放`、`4=全部释放(占用=拣货+释放量)`、`5=待释放`

## 调度平台（FLY-GEAR）

出库订单审核后需要触发调度平台 Job 推进库存预占；平台入口：`http://flygear.beta1.fn`，CAS 登录：`http://unicorn01.beta1.fn/login?locale=zh_CN&service=http%3A%2F%2Fflygear.beta1.fn%2Fportal.jsp`。

- 登录自动化：`GET` 登录页 → 解析隐藏字段 `execution` → 同 Session `POST` 表单（`username/password/execution/_eventId=submit/submit`）→ 跟随 ticket 重定向进入门户；`JSESSIONID`、`TGC` 等 Cookie 由 `requests.Session` 自动维护，不需要手写一次性值
- 触发接口：`POST /jobinfo/trigger`，表单 `id=<job_id>&executorParam=&addressList=`
- Job 映射规则（代码常量 + `flygear.jobs` 配置同时维护）：

| Job ID | Job 名称 | 说明 |
|---|---|---|
| `15238` | 统配预占库存 | 审核后触发，推进订单库存预占 |

配置示例（`environments.<env>.flygear`）：

```yaml
flygear:
  base_url: "http://flygear.beta1.fn"
  timeout: 15
  verify_ssl: false
  login:
    base_url: "http://unicorn01.beta1.fn"
    path: "/login"
    service: "http://flygear.beta1.fn/portal.jsp"
    locale: "zh_CN"
    payload:
      username: "<域账号>"
      password: "<明文密码>"
    submit_payload:
      _eventId: "submit"
      submit: "登录"
  jobs:
    "15238": "统配预占库存"
```

- fixture：`flygear_client`、`flygear_interface`、`flygear_job_mapping`、`flygear_stock_allocate_job`
- 登录密码在请求日志中已脱敏为 `***`；账号密码只放本地 `config/config.yaml` 和 Jenkins Secret File

## 当前覆盖

| 用例 | 文件 | 方法 | 路径 |
|---|---|---|---|
| WMS PC 登录 | `test_login.py` | POST | `/api/v1/sso/login/web` |
| 查询出库订单商品信息 | `api/test_outbound_order_goods.py` | GET | `/api/dc/outbound/order/goods/{goodsCode}` |
| 出库订单流程：校验/补齐分拣区库存 → 查询商品 → 创建出库订单 → 审核 → 触发统配预占库存 Job（写库，默认关闭） | `flow/test_outbound_order_create.py` | POST → GET → POST → POST → POST（库存不足时先 POST `/api/dc/inv/adjust/create`） | `/api/v1/inventory/dc/stock/getStockData` → `/api/dc/outbound/order/goods/{goodsCode}` → `/api/dc/outbound/order/create` → `/api/dc/outbound/order/audit/{orderNo}` → `/jobinfo/trigger` |

- 登录断言：HTTP 200、`WRITE_CORE`、`code=200`、`message=操作成功`、`accessToken/refreshToken` 非空、`userInfo.username` 正确
- 库存前置断言：`getStockData` 分页查询 `goodsCode=RTW914408`，按 `base_area.function_type=2` 实时取分拣区 `areaId`，筛出 `expDate > 明天`、`availableQty > 1` 的记录非空；若库存不足则调用 `POST /api/dc/inv/adjust/create` 给选定库存记录增加 100 库存（HTTP 200 + `WRITE_CREATE` + 成功契约）后重新查询并断言已满足条件
- 商品查询断言：HTTP 200、`READ_DETAIL`、`code=200`、`message=操作成功`、`data.goodsCode` 正确、`goodsName` 非空、`specs` 非空且字段完整
- 创建订单流程：先查商品信息，用真实规格、单位、温层构造明细；`tempLayer`、`goodsClass` 为空直接断言失败；创建断言 HTTP 200、`WRITE_CREATE`、`code=200`、`message=操作成功`、返回订单号非空
- 审核后触发查到的 `统配预占库存` Job（`15238`）：鉴权登录 200、触发接口 HTTP 200 + `WRITE_UPDATE` + `code=200`；轮询 DB 断言主表 `status=3/4`、明细 `alloc_status=3`、`allocated_qty=plan_qty`、`short_qty=0`；`ob_order_detail_reserve` 存在记录且 `SUM(reserve_qty)=plan_qty`
- 流程会写入真实出库单并触发真实 Job，没有清理接口，默认关闭：

```yaml
write_api:
  wms_outbound_create:
    enabled: false
```

> `config/config.yaml` 不提交，Jenkins 需要在 Secret File 中补上 `wms` 与 `flygear` 配置节点（含 `flygear.jobs` 的 `15238 -> 统配预占库存` 映射）。
