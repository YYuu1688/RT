"""全局区域映射加载。"""

from __future__ import annotations

from pathlib import Path

import yaml

ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_AREA_CONFIG_PATH = ROOT_DIR / "config" / "areas.yaml"


def load_area_config(
    path: str | Path = DEFAULT_AREA_CONFIG_PATH,
) -> dict[str, str]:
    """加载区域编码 -> 名称映射。"""
    config_path = Path(path)
    if not config_path.exists():
        raise FileNotFoundError(f"区域配置文件不存在：{config_path}")

    data = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    areas = data.get("areas") or {}
    if not isinstance(areas, dict):
        raise ValueError("areas 必须是对象")
    return {str(key): str(value) for key, value in areas.items()}


def area_name(area_mapping: dict[str, str], area_id: str) -> str:
    """按区域编码取名称。"""
    key = str(area_id)
    if key not in area_mapping:
        raise KeyError(f"未知区域编码：{area_id}")
    return area_mapping[key]


def area_id(area_mapping: dict[str, str], name: str) -> str:
    """按区域名称取编码。"""
    for key, value in area_mapping.items():
        if value == name:
            return key
    raise KeyError(f"未知区域名称：{name}")
