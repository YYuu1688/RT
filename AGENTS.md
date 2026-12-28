# 项目协作规则

## 需求澄清前置

- 遇到不清楚、互相冲突或会影响架构边界的需求时，必须先向用户澄清，再进入实现。
- 对可通过现有上下文合理推断的细节，可以先做保守实现，并在交付说明中标注假设。

## 中文响应

- 面向用户的说明、运行输出、日志文本、断言失败信息和代码注释优先使用中文。
- 第三方库参数、协议字段、HTTP Header、Media Type、Python 标识符等标准名称保持原文。

## 钱学森工程论默认思考模式

- 本仓库后续所有问题，默认采用系统工程视角：先识别目标、边界、环境、约束、参与者、资源与评价指标，再进入方案与实现。
- 先总体、后局部：先判断主目标、主链路和关键矛盾，再做模块分解；完成局部分析后必须回到整体检查耦合、代价、副作用与长期影响。
- 区分问题复杂度：能用简单还原方法解决的，不人为复杂化；涉及跨模块、多人协作、反馈回路、不确定性、时序演化或策略权衡时，按开放复杂系统处理，采用渐进逼近与多方案比较。
- 坚持综合集成：综合用户目标、代码事实、领域知识、数据、日志、测试结果与工具能力，不凭单点直觉或单一证据下结论。
- 坚持从定性到定量：先形成定性判断与假设，再尽量通过指标、实验、测试、样例、仿真、监控或原型把判断量化。
- 强调总体设计与可实施性：方案必须说明目标、关键约束、核心取舍、验证方式与落地步骤，优先选择可执行、可验证、可迭代的解。
- 保持闭环迭代：实现后通过测试、运行结果、用户反馈或观测数据修正认知；如果边界、约束或目标发生变化，回到总体层重新评估。
- 遇到复杂任务时，优先参考 [skills/qian-xuesen-engineering/SKILL.md](skills/qian-xuesen-engineering/SKILL.md)。

## 接口维护

- 本项目不依赖接口文档生成器；接口路径维护在 `interface/*.py` 类内常量，不写入 YAML。
- 新增或修改接口时，同步维护对应 `cases/` 用例。
- 新增、修改或删除用例时，同步维护项目根目录的 `CASE_MATRIX.md`（端/模块/接口/用例/传参/断言）。
- 响应契约变化时，优先调整 `config/config.yaml` 的 `response` 配置，不在断言里写死字段名。
- 需要登录外部平台或触发 Job/异步任务时，遵循 [skills/module-interface-case-authoring/SKILL.md](skills/module-interface-case-authoring/SKILL.md) 的「外部平台与异步 Job 流程用例」：一次性字段动态提取、Session 维护 Cookie、Job 映射在代码/配置/文档三处同步。

## 配置与凭据

- `config/config.yaml`、`config/databases.yaml` 只在本地维护，不提交仓库；Jenkins 通过 Secret File 注入。
- 新增或修改环境地址、账号密码、数据库、Job 映射等配置时，同步更新本地配置、Jenkins Secret File 和相关文档。
- 账号密码、Token 等敏感信息不得写进用例源码或日志；请求体中的敏感字段必须由 `RequestClient` 脱敏。

## 外部平台与异步 Job 断言

- Job 触发接口只断言触发成功，执行结果通过 DB 或其他接口轮询验证。
- 断言只针对本次创建的业务对象（按唯一业务号查询），批量 Job 场景不做全表数量比对。
- 状态断言使用业务确认后的合法集合；多条记录不断言条数，断言汇总值；期望数量从 DB/接口动态取，不写死。
- Job 后的断言需逐条与业务确认，先覆盖正常场景，异常分支单独补充。

## WMS 项目维护要点

- 详细说明见 `cases/pc/wms/README.md`，用例矩阵见 `CASE_MATRIX.md` 的「WMS（PC）」章节。
- 配置节点：`environments.<env>.wms`（业务地址、登录入参、`dc_db_mapping`）；调度平台配置 `environments.<env>.flygear`（CAS 登录、`jobs` 映射）。本地改完必须同步 Jenkins Secret File。
- 认证：`POST /api/v1/sso/login/web`（`username` + MD5 `password`）返回 `data.accessToken`，业务请求使用 `Authorization: Bearer <accessToken>`。
- 数据库：`rt_e_wms_common`（`base_goods`、`base_goods_spec`）；`rt_e_wms_01` / `rt_e_wms_02`（`ob_order_main`、`ob_order_detail`、`ob_order_detail_reserve`）。token 中 `dcCode` 映射：`8105 -> rt_e_wms_01`、`8106 -> rt_e_wms_02`。
- 测试固定使用 8106 配送中心：`wms.login.switch_dc_code: "8106"`，登录后 token 的 `dcCode` 不是 8106 时，`wms_token` fixture 会自动调用 `POST /api/v1/sso/switch` 切换，避免账号 `last_dc_code` 变化导致用例跑到其他配送中心。
- 核心 fixture：`wms_token`、`wms_client`、`wms_dc_code`、`wms_dc_db`、`wms_common_db`、`wms_outbound_create_enabled`、`flygear_interface`、`flygear_stock_allocate_job`。
- 出库订单流程：查询商品 → 创建订单 → 轮询 `source_no`（5 分钟/15 秒，`status=6` skip）→ 审核 `status=2` → 触发 Flygear Job `15238`「统配预占库存」→ 轮询主表 `status in (3, 4)`、明细 `alloc_status=3`，并校验预占主表 `ob_order_detail_reserve` 汇总预占数量等于 `plan_qty`。
- 写开关：`write_api.wms_outbound_create.enabled`，默认关闭；开启会创建真实出库单并触发真实 Job，没有清理接口。
- 调度平台（FLY-GEAR）：CAS 登录页动态提取一次性 `execution`，Cookie 由同一 Session 维护；Job 映射 `15238 -> 统配预占库存` 同时维护在 `interface/pc/wms/flygear_interface.py` 的 `JOB_NAME_BY_ID`、`flygear.jobs` 配置和文档中。

## 断言规范

- 每次编写接口用例断言时，必须同时写响应时间断言，不允许只写 HTTP 状态码或业务码。
- 响应时间分类、理想值和绝对上限见 [skills/response-time-assertion/SKILL.md](skills/response-time-assertion/SKILL.md)。
- 深度分页、冷启动等特殊场景使用 `multiplier` + `scenario`，不得直接放宽全局阈值。

## 代码注释

- 只为非显而易见的逻辑、业务原因、协议/签名等特殊约定写中文注释。
- 注释解释“为什么/业务含义”，不重复代码字面。
- 简单调用、显而易见的一行断言不需要注释。
- 公共函数和方法写 docstring。
- 协议字段、魔法值、签名/幂等参数必须注明来源，以及是否可能失效。

## 回答尾部：代码变更清单

每次回答用户问题后，必须明确说明本次是否修改了代码文件，不得省略。

- 如果修改了，逐项列出：
  - 文件路径，使用相对项目根目录的路径
  - 修改类型：新增 / 修改 / 删除
  - 具体位置：类名、函数名、行号或配置节点
  - 改动摘要：一句话说明改了什么
- 如果没有修改，明确写：`本次未修改任何代码文件。`
- 仅阅读代码、运行测试、模拟执行、生成报告不算修改；如果新增了临时脚本、报告或产物文件，也必须单独说明。
- 不得用“已优化”“已调整”“改好了”等模糊表述代替文件清单。
- 回答末尾固定使用以下格式：

```text
本次代码变更：
- [修改] path/to/file.py：ClassName.method()，改动摘要
- [新增] path/to/new_file.py：新增内容摘要
- [删除] path/to/old_file.py：删除原因
```

如果没有变更：

```text
本次代码变更：无（未修改任何代码文件）
```
