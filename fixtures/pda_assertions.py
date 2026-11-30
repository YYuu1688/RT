"""PDA 响应断言封装：每个方法对应一类明确断言。"""

from __future__ import annotations

from typing import Any

import requests


class PdaAssert:
    """PDA 通用响应断言。"""

    @staticmethod
    def success(response: requests.Response) -> dict[str, Any]:
        """断言 success=true，返回响应对象。"""
        body = response.json()
        assert isinstance(body, dict), f"响应应为对象，实际：{type(body)}"
        assert body.get("success") is True, (
            f"PDA success 不为 True，实际：{body.get('success')}，响应：{response.text}"
        )
        return body

    @staticmethod
    def position_list(
        response: requests.Response,
        *,
        require_non_empty: bool = False,
    ) -> list[dict[str, Any]]:
        """断言 data.positionList 是列表，返回库位列表。"""
        body = response.json()
        data = body.get("data")
        assert isinstance(data, dict), f"data 应为对象，实际：{type(data)}"

        position_list = data.get("positionList")
        assert isinstance(position_list, list), (
            f"data.positionList 应为列表，实际：{type(position_list)}"
        )

        if require_non_empty:
            assert position_list, "PDA 库位列表为空"

        return position_list

    @staticmethod
    def position_items(response: requests.Response) -> list[dict[str, Any]]:
        """断言每条库位包含必要字段，且库位号非空。"""
        body = response.json()
        data = body.get("data")
        assert isinstance(data, dict), f"data 应为对象，实际：{type(data)}"

        position_list = data.get("positionList")
        assert isinstance(position_list, list), (
            f"data.positionList 应为列表，实际：{type(position_list)}"
        )

        for index, item in enumerate(position_list):
            assert isinstance(item, dict), f"第 {index} 条库位不是对象：{type(item)}"

            # 每条库位至少包含类型、名称和库位号列表
            for field in ("positionType", "positionTypeName", "positionNoList"):
                assert field in item, f"第 {index} 条库位缺少字段：{field}"

            assert isinstance(item["positionNoList"], list), (
                f"第 {index} 条 positionNoList 应为列表"
            )
            # 库位号不能是空字符串
            for position_no in item["positionNoList"]:
                assert isinstance(position_no, str) and position_no.strip(), (
                    f"第 {index} 条存在空的库位号：{position_no!r}"
                )

        return position_list
