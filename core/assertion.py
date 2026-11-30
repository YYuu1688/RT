from __future__ import annotations

from typing import Any

import pytest
import requests

from core.utils import extract_json_path


class ApiAssert:
    """面向业务语义的断言工具。契约字段可通过 configure() 适配不同后端。"""

    BUSINESS_SUCCESS_CODE = 200
    BUSINESS_SUCCESS_MSG = "ok"

    _code_field = "code"
    _msg_field = "msg"
    _success_codes: tuple[Any, ...] = (200,)
    _success_msgs: tuple[str, ...] = ("ok",)

    @classmethod
    def configure(
        cls,
        *,
        code_field: str | None = None,
        msg_field: str | None = None,
        success_codes: tuple[Any, ...] | list[Any] | None = None,
        success_msgs: tuple[str, ...] | list[str] | None = None,
    ) -> None:
        """按后端响应契约调整 code/msg 字段与成功值。"""
        if code_field:
            cls._code_field = code_field
        if msg_field:
            cls._msg_field = msg_field
        if success_codes is not None:
            cls._success_codes = tuple(success_codes)
        if success_msgs is not None:
            cls._success_msgs = tuple(success_msgs)

    @staticmethod
    def status_code(response: requests.Response, expected: int | set[int] | list[int]) -> None:
        """校验 HTTP 状态码。"""
        expected_set = {expected} if isinstance(expected, int) else set(expected)
        assert response.status_code in expected_set, (
            f"HTTP 状态码不符合预期，期望：{sorted(expected_set)}，"
            f"实际：{response.status_code}，响应：{response.text}"
        )

    @staticmethod
    def response_time(response: requests.Response, max_ms: int) -> None:
        """校验响应耗时硬上限（简化版）；接口用例优先使用 core.performance。"""
        actual_ms = int(response.elapsed.total_seconds() * 1000)
        assert actual_ms <= max_ms, (
            f"响应耗时超出预期，期望 <= {max_ms}ms，实际 {actual_ms}ms"
        )

    @classmethod
    def skip_if_login_expired(cls, response: requests.Response) -> None:
        """当登录态失效时跳过用例，避免无效失败污染测试结果。"""
        if response.status_code == 401:
            pytest.skip("登录态已失效（HTTP 401），请检查登录账号或 token 配置")

        try:
            payload = response.json()
        except Exception:
            return
        if not isinstance(payload, dict):
            return

        code = payload.get(cls._code_field)
        message = payload.get(cls._msg_field)
        if str(code) == "401" and "登录" in str(message):
            pytest.skip("登录态已失效，请检查登录账号或 token 配置")

    @classmethod
    def business_code(
        cls,
        response: requests.Response,
        expected: int | set[int] | list[int] | None = None,
        *,
        field: str | None = None,
    ) -> None:
        """校验业务 code 字段，默认使用 response.success_codes；可用 field 覆盖字段名。"""
        if expected is None:
            expected_values = cls._success_codes
        elif isinstance(expected, int):
            expected_values = (expected,)
        else:
            expected_values = tuple(expected)
        expected_set = {str(value) for value in expected_values}

        code_field = field or cls._code_field
        actual_code = response.json().get(code_field)
        assert str(actual_code) in expected_set, (
            f"业务接口返回 {code_field} 不符合预期，期望：{sorted(expected_set)}，"
            f"实际：{actual_code}，响应：{response.text}"
        )

    @classmethod
    def business_msg(
        cls,
        response: requests.Response,
        expected: str | set[str] | list[str] | None = None,
    ) -> None:
        """校验业务消息字段，默认使用 response.success_msgs。"""
        if expected is None:
            expected_values = cls._success_msgs
        elif isinstance(expected, str):
            expected_values = (expected,)
        else:
            expected_values = tuple(expected)
        expected_set = set(expected_values)

        actual_msg = response.json().get(cls._msg_field)
        assert actual_msg in expected_set, (
            f"业务接口返回 {cls._msg_field} 不符合预期，期望：{sorted(expected_set)}，"
            f"实际：{actual_msg}，响应：{response.text}"
        )

    @staticmethod
    def json_path_equal(response: requests.Response, path: str, expected: Any) -> None:
        actual = extract_json_path(response.json(), path)
        assert actual == expected, f"JSON 字段 {path} 不符合预期，期望：{expected}，实际：{actual}"

    @staticmethod
    def json_path_exists(response: requests.Response, path: str) -> None:
        actual = extract_json_path(response.json(), path)
        assert actual is not None, f"JSON 字段不存在或为空：{path}"

    @staticmethod
    def body_contains(response: requests.Response, text: str) -> None:
        assert text in response.text, f"响应正文未包含目标文本：{text}"
