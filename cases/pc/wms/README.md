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
    code_field: "code"
    success_codes: [200]
    token_paths: ["data.accessToken"]
```

## 数据库

| 库 | 用途 | 表 |
|---|---|---|
| `rt_e_wms_common` | 商品主数据（查询接口） | `base_goods`、`base_goods_spec` |
| `rt_e_wms_01` | 配送中心库（dcCode=8105） | `ob_order_main`、`ob_order_detail` |
| `rt_e_wms_02` | 配送中心库（dcCode=8106，当前账号） | `ob_order_main`、`ob_order_detail` |

- token 里解析 `dcCode`，按 `wms.dc_db_mapping` 选择配送中心库
- fixture：`wms_common_db`、`wms_dc_code`、`wms_dc_db_name`、`wms_dc_db`
- 商品查询：接口字段与 `base_goods` / `base_goods_spec` 比对；接口 `packNum` 与 `base_goods_spec.pack_num` 不一致，暂不比对
- 出库订单流程：`ob_order_main` / `ob_order_detail` 字段与入参一致、主表/明细表数量各 +1；创建成功后 `status=1`
- 创建后轮询 `source_no`：总时长 5 分钟、每 15 秒查一次；`status=6` 时 `pytest.skip` 并在 skip 原因中标明订单号；超时后 `source_no` 仍为空则断言失败
- 轮询完成后调用审核接口，断言 HTTP 200、成功契约，DB 订单 `status=2`

## 当前覆盖

| 用例 | 文件 | 方法 | 路径 |
|---|---|---|---|
| WMS PC 登录 | `test_login.py` | POST | `/api/v1/sso/login/web` |
| 查询出库订单商品信息 | `api/test_outbound_order_goods.py` | GET | `/api/dc/outbound/order/goods/{goodsCode}` |
| 出库订单流程：查询商品 → 创建出库订单 → 审核（写库，默认关闭） | `flow/test_outbound_order_create.py` | GET → POST → POST | `/api/dc/outbound/order/goods/{goodsCode}` → `/api/dc/outbound/order/create` → `/api/dc/outbound/order/audit/{orderNo}` |

- 登录断言：HTTP 200、`WRITE_CORE`、`code=200`、`message=操作成功`、`accessToken/refreshToken` 非空、`userInfo.username` 正确
- 商品查询断言：HTTP 200、`READ_DETAIL`、`code=200`、`message=操作成功`、`data.goodsCode` 正确、`goodsName` 非空、`specs` 非空且字段完整
- 创建订单流程：先查商品信息，用真实规格、单位、温层构造明细；`tempLayer`、`goodsClass` 为空直接断言失败；创建断言 HTTP 200、`WRITE_CREATE`、`code=200`、`message=操作成功`、返回订单号非空
- 流程会写入真实出库单，没有清理接口，默认关闭：

```yaml
write_api:
  wms_outbound_create:
    enabled: false
```

> `config/config.yaml` 不提交，Jenkins 需要在 Secret File 中补上 `wms` 配置节点。
