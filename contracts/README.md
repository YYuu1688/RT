# 接口契约目录

按模块拆分，一个模块一个 JSON。

```text
contracts/
├── pc/
│   ├── login.json
│   └── fresh_produce_supplier_quotation.json
└── pda/
    └── position.json
```

## 约定

- 文件名与模块名一致，例如 `fresh_produce_supplier_quotation.json`。
- 同一个模块的所有接口写在该模块 JSON 的 `interfaces` 下，不跨模块混写。
- `module` 字段用于运行时选择客户端：
  - `pc_login` → `pc_login_client`
  - `pda` → `pda_client`
  - 其他 PC 业务模块 → `pc_module_client(module)`
- `base_url_env` 指向该模块的配置节点：
  - PC 业务模块：`pc.modules.<module>.base_url`
  - PC 登录：`pc.login.base_url`
  - PDA：`pda.base_url`
- 新增接口时，只改对应模块的 JSON，不动其他模块。
