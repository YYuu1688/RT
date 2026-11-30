from __future__ import annotations

import json
from typing import Any

import requests

from interface.base_interface import BaseInterface


class PdaInterface(BaseInterface):
    """PDA 端接口对象。"""

    HD_OFF_QUERY_POSITION_LIST_API = "/app/unified/forwarding/hdOffQryPositionList"

    def __init__(self, client, config) -> None:
        super().__init__(client, config)
        # PDA 使用自己的请求头，不沿用 SSO 业务的公共头。
        self.headers = dict(config.get_env("pda.headers", {}) or {})

    def query_position_list(
        self,
        payload: dict | None = None,
        params: dict | None = None,
        headers: dict[str, str] | None = None,
        raw_body: str | bytes | None = None,
    ) -> requests.Response:
        return self.request_api(
            "POST",
            self.HD_OFF_QUERY_POSITION_LIST_API,
            payload=payload,
            params=params,
            headers=headers,
            raw_body=raw_body,
        )

    def query_position_list_by_store(
        self,
        token: str,
        store_no: str | None = None,
        warehouse_no: str | None = None,
    ) -> requests.Response:
        """按门店查询库位列表，公共请求体与查询参数由配置组装。"""
        store_id = str(store_no or self.config.get_env("pda.store_id", "1001"))
        payload = self._build_payload(
            {"storeNo": store_id},
            token=token,
            store_id=store_id,
            warehouse_no=warehouse_no,
        )
        params = self.config.get_env("pda.query_params", {}) or {}

        # PDA 的 signature 基于原始 body 字节计算：必须用紧凑 JSON 发送，
        # 不能交给 requests 用 json= 重新序列化（会多出空格导致签名不一致）。
        raw_body = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
        return self.query_position_list(payload=payload, params=params, raw_body=raw_body)

    def _build_payload(
        self,
        data: dict[str, Any],
        *,
        token: str,
        store_id: str,
        warehouse_no: str | None = None,
    ) -> dict[str, Any]:
        """PDA 公共请求体，业务参数放在 data 中。"""
        return {
            "appVersionNo": self.config.get_env("pda.app_version_no", "7.9.10"),
            "data": data,
            "deviceId": self.config.get_env("pda.device_id", ""),
            "ipAddr": self.config.get_env("pda.ip_addr", ""),
            "osType": self.config.get_env("pda.os_type", 1, cast=int),
            "osVersionNo": self.config.get_env("pda.os_version_no", "10"),
            "storeId": store_id,
            "token": token,
            "viewSize": self.config.get_env("pda.view_size", "480x728"),
            "warehouseNo": str(
                warehouse_no or self.config.get_env("pda.warehouse_no", "10")
            ),
        }
