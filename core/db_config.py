"""模块级数据库配置加载。

数据库连接与主配置分离，按模块存放在 config/databases.yaml：

    default_module: "fresh_produce_supplier_quotation"
    modules:
      fresh_produce_supplier_quotation:
        host: ...
        port: 3306
        user: ...
        password: ...
        database: ...
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_DB_CONFIG_PATH = ROOT_DIR / "config" / "databases.yaml"


def load_database_config(
    path: str | Path = DEFAULT_DB_CONFIG_PATH,
) -> dict[str, Any]:
    """加载模块 -> 数据库映射文件。"""
    config_path = Path(path)
    if not config_path.exists():
        raise FileNotFoundError(f"数据库配置文件不存在：{config_path}")

    data = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise ValueError("数据库配置根节点必须是对象")
    return data


def get_default_module(config: dict[str, Any]) -> str:
    """默认数据库模块名。"""
    return str(config.get("default_module") or "").strip()


def get_module_db_config(
    config: dict[str, Any],
    module_name: str,
) -> dict[str, Any]:
    """按模块名读取数据库连接配置。"""
    modules = config.get("modules") or {}
    if not isinstance(modules, dict):
        raise ValueError("databases.modules 必须是对象")

    module_cfg = modules.get(module_name)
    if not isinstance(module_cfg, dict):
        raise KeyError(f"未配置模块数据库：{module_name}")
    return module_cfg
