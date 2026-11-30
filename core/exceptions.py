from __future__ import annotations


class ApiAutomationError(Exception):
    """接口自动化框架基础异常。"""


class ApiRequestError(ApiAutomationError):
    """请求发送或响应处理异常。"""


class AuthenticationError(ApiAutomationError):
    """鉴权流程异常。"""
