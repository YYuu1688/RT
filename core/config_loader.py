from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


class Config:
    """YAML 配置读取器"""

    def __init__(self, data: dict[str, Any], current_env: str) -> None:
        self._data = data
        self.current_env = current_env
        if self.get(["environments", current_env]) is None:
            available = "、".join((self.get("environments", {}) or {}).keys()) or "无"
            raise KeyError(f"未找到环境配置：{current_env}，当前可选：{available}")

    @classmethod
    def load(cls, path: str | Path = "config/config.yaml", env: str | None = None) -> "Config":
        config_path = Path(path)
        if not config_path.exists():
            example_path = config_path.with_name("config.example.yaml")
            if example_path.exists():
                raise FileNotFoundError(
                    f"配置文件不存在：{config_path}。请复制 {example_path} 为 {config_path}，并填写本地环境配置。"
                )
            raise FileNotFoundError(f"配置文件不存在：{config_path}")

        data = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
        current_env = env or data.get("default_env") or "dev"
        return cls(data, current_env)

    def get(self, path: str | list[str], default: Any = None, *, required: bool = False) -> Any:
        """从完整配置中读取值，例如：get("logging.level")。"""
        value = self._read(self._data, path, default)
        if required and value is default:
            raise KeyError(f"缺少必填配置：{self._format_path(path)}")
        return value

    def get_env(
        self,
        path: str | list[str],
        default: Any = None,
        *,
        required: bool = False,
        cast: type | None = None,
    ) -> Any:
        """从当前环境配置中读取值。"""
        value = self.get(["environments", self.current_env, *self._split_path(path)], default)

        if required and value is default:
            raise KeyError(f"缺少当前环境必填配置：{self.current_env}.{self._format_path(path)}")
        if cast is not None and value is not None:
            return cast(value)
        return value

    def _read(self, data: Any, path: str | list[str], default: Any) -> Any:
        current = data
        for part in self._split_path(path):
            if not isinstance(current, dict) or part not in current:
                return default
            current = current[part]
        return current

    def _split_path(self, path: str | list[str]) -> list[str]:
        if isinstance(path, str):
            return [part for part in path.split(".") if part]
        return path

    def _format_path(self, path: str | list[str]) -> str:
        return ".".join(self._split_path(path))


def load_config(path: str | Path = "config/config.yaml", env: str | None = None) -> Config:
    """加载项目配置。"""
    return Config.load(path, env)
