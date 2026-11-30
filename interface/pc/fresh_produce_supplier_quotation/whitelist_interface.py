from __future__ import annotations

from pathlib import Path

import requests

from interface.base_interface import BaseInterface


class WhitelistInterface(BaseInterface):
    """生鲜厂商报价系统 - 白名单接口。"""

    QUERY_LIST_API = "/portal/quote/whitelist/queryList"
    TEMPLATE_API = "/portal/quote/whitelist/getTemplate"
    IMPORT_PREVIEW_API = "/portal/quote/whitelist/importPreview"
    IMPORT_CONFIRM_API = "/portal/quote/whitelist/importConfirm"
    DELETE_API = "/portal/quote/whitelist/delete"

    def get_template(
        self,
        headers: dict[str, str] | None = None,
    ) -> requests.Response:
        """获取白名单模板下载地址。"""
        return self.request_api("GET", self.TEMPLATE_API, headers=headers)

    def import_preview(
        self,
        file_path: str | Path,
        headers: dict[str, str] | None = None,
    ) -> requests.Response:
        """上传 xlsx，返回导入预览结果。"""
        path = Path(file_path)
        files = {
            "file": (
                path.name,
                path.read_bytes(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        }
        return self.request_api(
            "POST",
            self.IMPORT_PREVIEW_API,
            files=files,
            headers=headers,
        )

    def import_confirm(
        self,
        payload: list[dict],
        headers: dict[str, str] | None = None,
    ) -> requests.Response:
        """确认导入预览结果，写入白名单。"""
        return self.request_api(
            "POST",
            self.IMPORT_CONFIRM_API,
            payload=payload,
            headers=headers,
        )

    def delete(
        self,
        ids: list[int] | list[str],
        headers: dict[str, str] | None = None,
    ) -> requests.Response:
        """按记录 id 删除白名单；请求体是 id 数组，例如 [150]。"""
        return self.request_api(
            "POST",
            self.DELETE_API,
            payload=[int(record_id) for record_id in ids],
            headers=headers,
        )

    def query_list(
        self,
        area_id: str = "1",
        page_no: int = 1,
        page_size: int = 100,
        item_no: str | None = None,
        headers: dict[str, str] | None = None,
    ) -> requests.Response:
        """按区域分页查询白名单；传 item_no 时做精准搜索。"""
        payload = {
            "areaId": str(area_id),
            "pageNo": page_no,
            "pageSize": page_size,
        }
        if item_no:
            payload["itemNo"] = str(item_no)
        return self.request_api("POST", self.QUERY_LIST_API, payload=payload, headers=headers)
