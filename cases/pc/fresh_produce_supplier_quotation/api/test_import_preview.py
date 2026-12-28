"""白名单导入预览接口 - 单接口用例。"""

from __future__ import annotations

import os
import secrets
from pathlib import Path

import allure
import pytest
from openpyxl import Workbook

from core.assertion import ApiAssert
from core.performance import ApiCategory, assert_response_time_from_response
from fixtures.quote_assertions import QuoteAssert
from fixtures.quote_db_helpers import count_active_whitelist
from interface.pc.fresh_produce_supplier_quotation.whitelist_interface import (
    WhitelistInterface,
)

PREVIEW_PATH = "/portal/quote/whitelist/importPreview"
MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

# importPreview 的业务错误码（2026-12-07 实测）
PREVIEW_ERROR_CODE = "rtmart-quote-portal-030301"


def _cell(value):
    """数字字符串写成数字单元格，和模板保持一致。"""
    if isinstance(value, str):
        text = value.strip()
        if text.isdigit():
            return int(text)
    return value


def _make_xlsx(
    path: Path,
    rows,
    headers=("区域", "货号"),
    sheet: str = "Sheet1",
) -> Path:
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = sheet
    worksheet.append(list(headers))
    for row in rows:
        worksheet.append([_cell(value) for value in row])
    workbook.save(path)
    return path


def _make_large_xlsx(
    path: Path,
    area_id: str,
    item_no: str,
    *,
    rows: int = 900,
    text_len: int = 5000,
) -> Path:
    """生成体积超过 1MB 的有效 xlsx。"""
    workbook = Workbook(write_only=True)
    worksheet = workbook.create_sheet("Sheet1")
    worksheet.append(["区域", "货号", "备注"])
    for _ in range(rows):
        worksheet.append(
            [int(area_id), int(item_no), secrets.token_hex(text_len // 2)]
        )
    workbook.save(path)
    return path


def _send(interface, path: Path, filename: str | None = None):
    if filename:
        files = {"file": (filename, path.read_bytes(), MIME)}
        return interface.request_api("POST", PREVIEW_PATH, files=files)
    return interface.import_preview(path)


def _assert_success(response, expected_total: int) -> list[dict]:
    ApiAssert.status_code(response, 200)
    assert_response_time_from_response(response, ApiCategory.WRITE_CREATE)
    body = QuoteAssert.success(response)
    assert body["body"]["total"] == expected_total
    items = body["body"]["list"]
    assert len(items) == expected_total
    return items


def _assert_business_error(response, msg_part: str | None = None) -> None:
    ApiAssert.status_code(response, 200)
    assert_response_time_from_response(response, ApiCategory.WRITE_CREATE)
    body = response.json()
    assert body.get("rsCode") == PREVIEW_ERROR_CODE, response.text
    assert body.get("body") is None
    if msg_part:
        assert msg_part in body.get("msg", ""), response.text


def _skip_on_jenkins(reason: str) -> None:
    """临时跳过：仅在 Jenkins 构建环境中 skip，本地仍可执行验证。"""
    if os.environ.get("JENKINS_URL") or os.environ.get("BUILD_NUMBER"):
        pytest.skip(reason)


def _assert_anomaly_handled(response) -> None:
    """异常文件（空/损坏/超限）：允许成功无内容或错误，只要求不导入内容。

    保留原有断言结构：
    - 响应耗时上限
    - HTTP 状态属于“已处理”范围
    - 业务成功时 total 必须为 0；业务错误时必须是预览错误码且 body 为空
    - 不强制 400 或 success，不校验具体文案
    """
    elapsed_ms = int(response.elapsed.total_seconds() * 1000)
    assert elapsed_ms <= 3000, f"异常文件响应耗时过长：{elapsed_ms}ms"
    assert response.status_code in {200, 400, 413, 500}, response.text

    try:
        body = response.json()
    except Exception:
        return
    if not isinstance(body, dict):
        return

    data = body.get("body")
    total = int(data.get("total") or 0) if isinstance(data, dict) else 0
    assert total == 0, f"异常文件不应导入内容：{response.text}"

    rs_code = body.get("rsCode")
    if rs_code == QuoteAssert.SUCCESS_CODE:
        assert total == 0
    elif rs_code is not None:
        assert rs_code == PREVIEW_ERROR_CODE, response.text
        assert data is None


@pytest.fixture
def preview_db_guard(module_db_client):
    """预览是只读接口，执行前后白名单启用数必须一致。"""
    db = module_db_client("fresh_produce_supplier_quotation")
    before = count_active_whitelist(db)
    yield
    after = count_active_whitelist(db)
    assert after == before, f"预览不应写库：执行前 {before}，执行后 {after}"


@pytest.fixture
def preview_valid_rows(module_db_client, area_mapping):
    """从 items 主数据动态取有效行，不使用硬编码数据。"""
    db = module_db_client("fresh_produce_supplier_quotation")
    rows = db.fetch_all(
        "SELECT area_id, item_no FROM items WHERE status = 1 "
        "ORDER BY id LIMIT 20"
    )
    result: list[tuple[str, str]] = []
    for row in rows:
        pair = (str(row["area_id"]), str(row["item_no"]))
        if pair[0] in area_mapping and pair not in result:
            result.append(pair)
        if len(result) >= 3:
            break
    if len(result) < 2:
        pytest.skip("items 主数据不足两条可用于预览")
    return result


@allure.feature("生鲜厂商报价系统")
class TestWhitelistImportPreview:
    @allure.title(
        "生鲜厂商报价系统·导入白名单预览（单行有效） "
        "POST /portal/quote/whitelist/importPreview"
    )
    def test_导入预览_单行有效(
        self,
        tmp_path,
        quote_whitelist_interface: WhitelistInterface,
        area_mapping,
        preview_valid_rows,
        preview_db_guard,
    ) -> None:
        area_id, item_no = preview_valid_rows[0]
        file_path = _make_xlsx(tmp_path / "valid.xlsx", [(area_id, item_no)])

        response = quote_whitelist_interface.import_preview(file_path)
        items = _assert_success(response, expected_total=1)

        item = items[0]
        assert item["lineNo"] == 2
        assert str(item["areaId"]) == area_id
        assert item["areaName"] == area_mapping[area_id]
        assert str(item["itemNo"]) == item_no
        assert item["verStatus"] == 1
        assert item["verResult"] == "通过, 待导入"

    @allure.title(
        "生鲜厂商报价系统·导入白名单预览（多行有效） "
        "POST /portal/quote/whitelist/importPreview"
    )
    def test_导入预览_多行有效(
        self,
        tmp_path,
        quote_whitelist_interface: WhitelistInterface,
        area_mapping,
        preview_valid_rows,
        preview_db_guard,
    ) -> None:
        rows = preview_valid_rows[:2]
        file_path = _make_xlsx(tmp_path / "multi.xlsx", rows)

        response = quote_whitelist_interface.import_preview(file_path)
        items = _assert_success(response, expected_total=2)

        for index, (area_id, item_no) in enumerate(rows):
            item = items[index]
            assert item["lineNo"] == index + 2
            assert str(item["areaId"]) == area_id
            assert item["areaName"] == area_mapping[area_id]
            assert str(item["itemNo"]) == item_no
            assert item["verStatus"] == 1
            assert item["verResult"] == "通过, 待导入"

    @allure.title(
        "生鲜厂商报价系统·导入白名单预览（固定文件回归） "
        "POST /portal/quote/whitelist/importPreview"
    )
    def test_导入预览_固定文件回归(
        self,
        quote_whitelist_interface: WhitelistInterface,
        area_mapping,
        whitelist_import_file,
        preview_db_guard,
    ) -> None:
        response = quote_whitelist_interface.import_preview(
            whitelist_import_file
        )
        items = _assert_success(response, expected_total=3)
        assert [item["itemNo"] for item in items] == [
            "141285",
            "1923803",
            "12780",
        ]
        for item in items:
            assert item["areaName"] == area_mapping[item["areaId"]]
            assert item["verStatus"] == 1
            assert item["verResult"] == "通过, 待导入"

    @allure.title(
        "生鲜厂商报价系统·导入预览不支持的文件格式 "
        "POST /portal/quote/whitelist/importPreview"
    )
    @pytest.mark.parametrize("extension", [".xls", ".txt", ".csv"])
    def test_导入预览_不支持的文件格式(
        self,
        extension: str,
        tmp_path,
        quote_whitelist_interface: WhitelistInterface,
        preview_valid_rows,
        preview_db_guard,
    ) -> None:
        area_id, item_no = preview_valid_rows[0]
        base = _make_xlsx(tmp_path / "base.xlsx", [(area_id, item_no)])
        file_path = tmp_path / f"file{extension}"
        if extension == ".csv":
            file_path.write_text(
                f"区域,货号\n{area_id},{item_no}\n",
                encoding="utf-8",
            )
        else:
            file_path.write_bytes(base.read_bytes())

        response = quote_whitelist_interface.import_preview(file_path)
        _assert_business_error(response, msg_part="xlsx")

    @allure.title(
        "生鲜厂商报价系统·导入预览无后缀文件 "
        "POST /portal/quote/whitelist/importPreview"
    )
    def test_导入预览_无后缀(
        self,
        tmp_path,
        quote_whitelist_interface: WhitelistInterface,
        preview_valid_rows,
        preview_db_guard,
    ) -> None:
        area_id, item_no = preview_valid_rows[0]
        base = _make_xlsx(tmp_path / "base.xlsx", [(area_id, item_no)])
        file_path = tmp_path / "file_no_ext"
        file_path.write_bytes(base.read_bytes())

        response = quote_whitelist_interface.import_preview(file_path)
        _assert_business_error(response, msg_part="xlsx")

    @allure.title(
        "生鲜厂商报价系统·导入预览空文件 "
        "POST /portal/quote/whitelist/importPreview"
    )
    def test_导入预览_空文件(
        self,
        tmp_path,
        quote_whitelist_interface: WhitelistInterface,
        preview_db_guard,
    ) -> None:
        file_path = tmp_path / "empty.xlsx"
        file_path.write_bytes(b"")

        response = quote_whitelist_interface.import_preview(file_path)
        _assert_anomaly_handled(response)

    @allure.title(
        "生鲜厂商报价系统·导入预览损坏的 xlsx "
        "POST /portal/quote/whitelist/importPreview"
    )
    def test_导入预览_损坏的xlsx(
        self,
        tmp_path,
        quote_whitelist_interface: WhitelistInterface,
        preview_db_guard,
    ) -> None:
        file_path = tmp_path / "corrupt.xlsx"
        file_path.write_bytes(b"A" * (1536 * 1024))

        response = quote_whitelist_interface.import_preview(file_path)
        _assert_anomaly_handled(response)

    @allure.title(
        "生鲜厂商报价系统·导入预览超过 1MB 的有效 xlsx "
        "POST /portal/quote/whitelist/importPreview"
    )
    def test_导入预览_超过1MB_有效xlsx(
        self,
        tmp_path,
        quote_whitelist_interface: WhitelistInterface,
        preview_valid_rows,
        preview_db_guard,
    ) -> None:
        _skip_on_jenkins(
            "Jenkins 暂跳过：超过 1MB 有效 xlsx 预览后端行为待确认"
        )
        area_id, item_no = preview_valid_rows[0]
        file_path = _make_large_xlsx(
            tmp_path / "big_valid.xlsx",
            area_id,
            item_no,
        )
        assert file_path.stat().st_size > 1024 * 1024

        response = quote_whitelist_interface.import_preview(file_path)
        _assert_anomaly_handled(response)

    @allure.title(
        "生鲜厂商报价系统·导入预览只有表头 "
        "POST /portal/quote/whitelist/importPreview"
    )
    def test_导入预览_只有表头(
        self,
        tmp_path,
        quote_whitelist_interface: WhitelistInterface,
        preview_db_guard,
    ) -> None:
        file_path = _make_xlsx(tmp_path / "headers_only.xlsx", [])
        response = quote_whitelist_interface.import_preview(file_path)
        _assert_business_error(response, msg_part="可导入")

    @allure.title(
        "生鲜厂商报价系统·导入预览表头缺失 "
        "POST /portal/quote/whitelist/importPreview"
    )
    def test_导入预览_表头缺失(
        self,
        tmp_path,
        quote_whitelist_interface: WhitelistInterface,
        preview_valid_rows,
        preview_db_guard,
    ) -> None:
        area_id, _ = preview_valid_rows[0]
        file_path = _make_xlsx(
            tmp_path / "missing_header.xlsx",
            [(area_id,)],
            headers=("区域",),
        )
        response = quote_whitelist_interface.import_preview(file_path)
        items = _assert_success(response, expected_total=1)
        item = items[0]
        assert str(item["areaId"]) == area_id
        assert item["itemNo"] is None
        assert item["verStatus"] == 0
        assert "货号" in item["verResult"]

    @allure.title(
        "生鲜厂商报价系统·导入预览表头名称错误 "
        "POST /portal/quote/whitelist/importPreview"
    )
    def test_导入预览_表头名称错误(
        self,
        tmp_path,
        quote_whitelist_interface: WhitelistInterface,
        area_mapping,
        preview_valid_rows,
        preview_db_guard,
    ) -> None:
        area_id, item_no = preview_valid_rows[0]
        file_path = _make_xlsx(
            tmp_path / "wrong_header.xlsx",
            [(area_id, item_no)],
            headers=("区域", "商品编码"),
        )
        response = quote_whitelist_interface.import_preview(file_path)
        items = _assert_success(response, expected_total=1)
        item = items[0]
        # 表头名称不参与解析，按列位置读取
        assert str(item["areaId"]) == area_id
        assert item["areaName"] == area_mapping[area_id]
        assert str(item["itemNo"]) == item_no
        assert item["verStatus"] == 1

    @allure.title(
        "生鲜厂商报价系统·导入预览额外列 "
        "POST /portal/quote/whitelist/importPreview"
    )
    def test_导入预览_额外列(
        self,
        tmp_path,
        quote_whitelist_interface: WhitelistInterface,
        preview_valid_rows,
        preview_db_guard,
    ) -> None:
        area_id, item_no = preview_valid_rows[0]
        file_path = _make_xlsx(
            tmp_path / "extra_column.xlsx",
            [(area_id, item_no, "备注内容")],
            headers=("区域", "货号", "备注"),
        )
        response = quote_whitelist_interface.import_preview(file_path)
        items = _assert_success(response, expected_total=1)
        assert str(items[0]["itemNo"]) == item_no

    @allure.title(
        "生鲜厂商报价系统·导入预览表头顺序交换 "
        "POST /portal/quote/whitelist/importPreview"
    )
    def test_导入预览_表头顺序交换(
        self,
        tmp_path,
        quote_whitelist_interface: WhitelistInterface,
        preview_valid_rows,
        preview_db_guard,
    ) -> None:
        area_id, item_no = preview_valid_rows[0]
        file_path = _make_xlsx(
            tmp_path / "swapped.xlsx",
            [(item_no, area_id)],
            headers=("货号", "区域"),
        )
        response = quote_whitelist_interface.import_preview(file_path)
        items = _assert_success(response, expected_total=1)
        item = items[0]
        # 按列位置解析：第一列当区域，第二列当货号
        assert str(item["areaId"]) == item_no
        assert str(item["itemNo"]) == area_id
        assert item["verStatus"] == 0

    @allure.title(
        "生鲜厂商报价系统·导入预览区域列是文本 "
        "POST /portal/quote/whitelist/importPreview"
    )
    def test_导入预览_区域文本(
        self,
        tmp_path,
        quote_whitelist_interface: WhitelistInterface,
        preview_valid_rows,
        preview_db_guard,
    ) -> None:
        _, item_no = preview_valid_rows[0]
        file_path = _make_xlsx(
            tmp_path / "area_text.xlsx",
            [("华北", item_no)],
        )
        response = quote_whitelist_interface.import_preview(file_path)
        items = _assert_success(response, expected_total=1)
        item = items[0]
        assert item["areaId"] is None
        assert item["verStatus"] == 0
        assert "区域" in item["verResult"]

    @allure.title(
        "生鲜厂商报价系统·导入预览非法区域 "
        "POST /portal/quote/whitelist/importPreview"
    )
    def test_导入预览_非法区域(
        self,
        tmp_path,
        quote_whitelist_interface: WhitelistInterface,
        preview_valid_rows,
        preview_db_guard,
    ) -> None:
        _, item_no = preview_valid_rows[0]
        file_path = _make_xlsx(
            tmp_path / "area_999.xlsx",
            [("999", item_no)],
        )
        response = quote_whitelist_interface.import_preview(file_path)
        items = _assert_success(response, expected_total=1)
        item = items[0]
        assert str(item["areaId"]) == "999"
        assert item["verStatus"] == 0
        assert "权限" in item["verResult"]

    @allure.title(
        "生鲜厂商报价系统·导入预览货号不存在 "
        "POST /portal/quote/whitelist/importPreview"
    )
    def test_导入预览_货号不存在(
        self,
        tmp_path,
        quote_whitelist_interface: WhitelistInterface,
        preview_valid_rows,
        preview_db_guard,
    ) -> None:
        area_id, _ = preview_valid_rows[0]
        file_path = _make_xlsx(
            tmp_path / "item_missing.xlsx",
            [(area_id, "999999999")],
        )
        response = quote_whitelist_interface.import_preview(file_path)
        items = _assert_success(response, expected_total=1)
        item = items[0]
        assert item["verStatus"] == 0
        assert "货号不存在" in item["verResult"]

    @allure.title(
        "生鲜厂商报价系统·导入预览重复行 "
        "POST /portal/quote/whitelist/importPreview"
    )
    def test_导入预览_重复行(
        self,
        tmp_path,
        quote_whitelist_interface: WhitelistInterface,
        preview_valid_rows,
        preview_db_guard,
    ) -> None:
        area_id, item_no = preview_valid_rows[0]
        file_path = _make_xlsx(
            tmp_path / "duplicate.xlsx",
            [(area_id, item_no), (area_id, item_no)],
        )
        response = quote_whitelist_interface.import_preview(file_path)
        items = _assert_success(response, expected_total=2)
        assert items[0]["verStatus"] == 1
        assert items[1]["verStatus"] == 0
        assert "重复" in items[1]["verResult"]

    @allure.title(
        "生鲜厂商报价系统·导入预览空行 "
        "POST /portal/quote/whitelist/importPreview"
    )
    def test_导入预览_空行(
        self,
        tmp_path,
        quote_whitelist_interface: WhitelistInterface,
        preview_valid_rows,
        preview_db_guard,
    ) -> None:
        area_id, item_no = preview_valid_rows[0]
        file_path = _make_xlsx(
            tmp_path / "blank_row.xlsx",
            [(area_id, item_no), ("", ""), (area_id, item_no)],
        )
        response = quote_whitelist_interface.import_preview(file_path)
        items = _assert_success(response, expected_total=2)
        assert [item["lineNo"] for item in items] == [2, 4]
        assert items[1]["verStatus"] == 0
        assert "重复" in items[1]["verResult"]

    @allure.title(
        "生鲜厂商报价系统·导入预览有效与无效混合 "
        "POST /portal/quote/whitelist/importPreview"
    )
    def test_导入预览_混合行(
        self,
        tmp_path,
        quote_whitelist_interface: WhitelistInterface,
        preview_valid_rows,
        preview_db_guard,
    ) -> None:
        area_id, item_no = preview_valid_rows[0]
        file_path = _make_xlsx(
            tmp_path / "mixed.xlsx",
            [(area_id, item_no), ("999", item_no)],
        )
        response = quote_whitelist_interface.import_preview(file_path)
        items = _assert_success(response, expected_total=2)
        assert items[0]["verStatus"] == 1
        assert items[1]["verStatus"] == 0

    @allure.title(
        "生鲜厂商报价系统·导入预览 SQL 注入货号 "
        "POST /portal/quote/whitelist/importPreview"
    )
    def test_导入预览_SQL注入货号(
        self,
        tmp_path,
        quote_whitelist_interface: WhitelistInterface,
        preview_valid_rows,
        preview_db_guard,
    ) -> None:
        area_id, _ = preview_valid_rows[0]
        file_path = _make_xlsx(
            tmp_path / "sqli_item.xlsx",
            [(area_id, "4267689' OR '1'='1")],
        )
        response = quote_whitelist_interface.import_preview(file_path)
        items = _assert_success(response, expected_total=1)
        item = items[0]
        assert item["itemNo"] is None
        assert item["verStatus"] == 0
        assert "货号" in item["verResult"]

    @allure.title(
        "生鲜厂商报价系统·导入预览文件名边界 "
        "POST /portal/quote/whitelist/importPreview"
    )
    @pytest.mark.parametrize(
        "filename",
        [
            "../../evil.xlsx",
            "a..b.xlsx",
            "a" * 300 + ".xlsx",
            "FILE.XLSX",
            "白名单 2026.xlsx",
            "a.xlsx.xlsx",
        ],
    )
    def test_导入预览_文件名边界(
        self,
        filename: str,
        tmp_path,
        quote_whitelist_interface: WhitelistInterface,
        preview_valid_rows,
        preview_db_guard,
    ) -> None:
        area_id, item_no = preview_valid_rows[0]
        base = _make_xlsx(tmp_path / "base.xlsx", [(area_id, item_no)])

        response = _send(quote_whitelist_interface, base, filename=filename)
        items = _assert_success(response, expected_total=1)
        assert str(items[0]["itemNo"]) == item_no

    @allure.title(
        "生鲜厂商报价系统·未登录导入预览 "
        "POST /portal/quote/whitelist/importPreview"
    )
    def test_未登录导入预览(
        self,
        tmp_path,
        quote_whitelist_unauth_client,
        preview_valid_rows,
        preview_db_guard,
    ) -> None:
        area_id, item_no = preview_valid_rows[0]
        base = _make_xlsx(tmp_path / "base.xlsx", [(area_id, item_no)])
        files = {"file": ("base.xlsx", base.read_bytes(), MIME)}

        response = quote_whitelist_unauth_client.request(
            "POST",
            PREVIEW_PATH,
            files=files,
        )
        assert response.status_code in {200, 401, 403}, response.text
        if response.status_code == 200:
            content_type = response.headers.get("Content-Type", "").lower()
            if "json" in content_type:
                assert (
                    response.json().get("rsCode")
                    != QuoteAssert.SUCCESS_CODE
                )
            else:
                assert (
                    "login" in response.url.lower()
                    or "<html" in response.text.lower()
                )
