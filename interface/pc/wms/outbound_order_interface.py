from __future__ import annotations

import requests

from interface.base_interface import BaseInterface


class OutboundOrderInterface(BaseInterface):
    """WMS DC 出库订单接口。"""

    CREATE_ORDER_API = "/api/dc/outbound/order/create"
    AUDIT_ORDER_API = "/api/dc/outbound/order/audit/{order_no}"

    def create_order(
        self,
        payload: dict,
        headers: dict[str, str] | None = None,
    ) -> requests.Response:
        """创建出库订单。"""
        return self.request_api(
            "POST",
            self.CREATE_ORDER_API,
            payload=payload,
            headers=headers,
        )

    def audit_order(
        self,
        order_no: str,
        headers: dict[str, str] | None = None,
    ) -> requests.Response:
        """审核出库订单；成功后订单 status 变为 2。"""
        return self.request_api(
            "POST",
            self.AUDIT_ORDER_API.format(order_no=order_no),
            headers=headers,
        )
