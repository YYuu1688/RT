from __future__ import annotations

from abc import ABC, abstractmethod


class AuthProvider(ABC):
    """鉴权抽象。登录成功后返回需要注入请求头的 token。"""

    @abstractmethod
    def login(self) -> str:
        """执行登录并返回 token。"""
