"""生鲜厂商报价系统响应断言。"""

from __future__ import annotations

from typing import Any

import requests


class QuoteAssert:
    """报价门户通用响应断言。"""

    SUCCESS_CODE = "00000000"
    SUCCESS_MSG = "Success"

    @staticmethod
    def success(response: requests.Response) -> dict[str, Any]:
        """断言 rsCode=00000000 且 msg=Success。"""
        body = response.json()
        assert isinstance(body, dict), f"响应应为对象，实际：{type(body)}"
        assert body.get("rsCode") == QuoteAssert.SUCCESS_CODE, (
            f"rsCode 不符合预期，期望：{QuoteAssert.SUCCESS_CODE}，"
            f"实际：{body.get('rsCode')}，响应：{response.text}"
        )
        assert body.get("msg") == QuoteAssert.SUCCESS_MSG, (
            f"msg 不符合预期，期望：{QuoteAssert.SUCCESS_MSG}，"
            f"实际：{body.get('msg')}，响应：{response.text}"
        )
        return body

    @staticmethod
    def template_url(response: requests.Response) -> str:
        """断言模板响应成功，并返回 .xlsx 下载地址。"""
        body = QuoteAssert.success(response)
        url = body.get("body")
        assert isinstance(url, str) and url.strip(), (
            f"模板地址为空，响应：{response.text}"
        )

        url = url.strip()
        assert url.startswith(("http://", "https://")), (
            f"模板地址格式异常：{url}"
        )
        assert url.lower().endswith(".xlsx"), (
            f"模板文件后缀不是 .xlsx：{url}"
        )
        return url

    @staticmethod
    def import_preview(
        response: requests.Response,
        *,
        expected_total: int | None = None,
    ) -> list[dict[str, Any]]:
        """断言导入预览响应结构，返回预览明细。"""
        body = QuoteAssert.success(response)
        data = body.get("body")
        assert isinstance(data, dict), f"body 应为对象，实际：{type(data)}"

        items = data.get("list")
        assert isinstance(items, list), f"body.list 应为列表，实际：{type(items)}"

        total = data.get("total")
        assert isinstance(total, int), f"body.total 应为整数，实际：{total!r}"
        if expected_total is not None:
            assert total == expected_total, (
                f"预览总数不一致：期望 {expected_total}，实际 {total}"
            )
        assert len(items) == total, (
            f"预览明细数量不一致：total={total}，list={len(items)}"
        )

        for index, item in enumerate(items):
            assert isinstance(item, dict), f"第 {index} 条预览不是对象：{type(item)}"
            for field in ("lineNo", "itemNo", "verStatus", "verResult"):
                assert field in item, f"第 {index} 条预览缺少字段：{field}"

        return items

    @staticmethod
    def pagination(
        response: requests.Response,
        *,
        page_no: int,
        page_size: int,
    ) -> dict[str, Any]:
        """断言分页字段。"""
        page = response.json().get("body")
        assert isinstance(page, dict), f"body 应为对象，实际：{type(page)}"
        assert isinstance(page.get("total"), int), (
            f"body.total 应为整数，实际：{page.get('total')!r}"
        )
        assert page.get("pageNo") == page_no, (
            f"body.pageNo 不符合预期，期望：{page_no}，实际：{page.get('pageNo')}"
        )
        assert page.get("pageSize") == page_size, (
            f"body.pageSize 不符合预期，期望：{page_size}，实际：{page.get('pageSize')}"
        )
        return page

    @staticmethod
    def whitelist_items(
        response: requests.Response,
        *,
        require_non_empty: bool = False,
    ) -> list[dict[str, Any]]:
        """断言白名单列表结构，返回列表。"""
        page = response.json().get("body") or {}
        items = page.get("list")
        assert isinstance(items, list), f"body.list 应为列表，实际：{type(items)}"

        if require_non_empty:
            assert items, "白名单列表为空"

        for index, item in enumerate(items):
            assert isinstance(item, dict), f"第 {index} 条白名单不是对象：{type(item)}"
            for field in (
                "id",
                "areaId",
                "areaName",
                "itemNo",
                "itemName",
                "categoryName",
                "lineName",
            ):
                assert field in item, f"第 {index} 条白名单缺少字段：{field}"

        return items
