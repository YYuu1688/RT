"""文件下载断言。"""

from __future__ import annotations

import io
from pathlib import Path

import requests
from openpyxl import load_workbook


class FileAssert:
    """文件下载断言。"""

    XLSX_CONTENT_TYPE = (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    XLSX_MAGIC = b"PK\x03\x04"

    @staticmethod
    def xlsx(
        response: requests.Response,
        *,
        sheet_name: str,
        expected_headers: tuple[str, ...],
        save_to: Path | None = None,
    ) -> bytes:
        """校验 xlsx 下载结果；sheet 和表头由调用方按接口约定传入。"""
        assert response.status_code == 200, (
            f"文件下载 HTTP 异常：{response.status_code}"
        )

        content_type = response.headers.get("Content-Type", "")
        assert content_type.lower() == FileAssert.XLSX_CONTENT_TYPE, (
            f"文件 Content-Type 异常：{content_type}"
        )

        content = response.content
        assert content, "下载文件为空"
        assert content[:4] == FileAssert.XLSX_MAGIC, (
            f"文件头不是 XLSX/ZIP：{content[:8].hex()}"
        )

        if save_to is not None:
            save_to.parent.mkdir(parents=True, exist_ok=True)
            save_to.write_bytes(content)

        workbook = load_workbook(
            io.BytesIO(content),
            read_only=True,
            data_only=True,
        )
        try:
            assert sheet_name in workbook.sheetnames, (
                f"模板 sheet 不存在：{sheet_name}，实际：{workbook.sheetnames}"
            )
            worksheet = workbook[sheet_name]
            first_row = next(
                worksheet.iter_rows(min_row=1, max_row=1, values_only=True),
                (),
            )
            assert tuple(first_row) == tuple(expected_headers), (
                f"模板表头不一致：期望 {expected_headers}，实际 {tuple(first_row)}"
            )
        finally:
            workbook.close()

        return content
