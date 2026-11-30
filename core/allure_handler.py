from __future__ import annotations

from contextlib import nullcontext
import json
from typing import Any

try:  # pragma: no cover - 仅在安装 allure-pytest 后启用真实附件。
    import allure
except ImportError:  # pragma: no cover
    allure = None


def step(title: str):
    """创建 Allure 步骤；未安装 Allure 时保持无副作用。"""
    if allure is None:
        return nullcontext()
    return allure.step(title)


def attach_json(name: str, payload: Any) -> None:
    """以 JSON 附件记录结构化上下文。"""
    if allure is None:
        return
    allure.attach(
        json.dumps(payload, ensure_ascii=False, indent=2, default=str),
        name=name,
        attachment_type=allure.attachment_type.JSON,
    )


def attach_text(name: str, payload: str) -> None:
    """以文本附件记录日志或失败上下文。"""
    if allure is None:
        return
    allure.attach(payload, name=name, attachment_type=allure.attachment_type.TEXT)

