from __future__ import annotations

import requests

from interface.base_interface import BaseInterface


class OutboundOrderGoodsInterface(BaseInterface):
    """WMS DC 出库订单商品信息接口。"""

    GET_GOODS_API = "/api/dc/outbound/order/goods/{goods_code}"

    def get_goods(
        self,
        goods_code: str,
        headers: dict[str, str] | None = None,
    ) -> requests.Response:
        """按商品编码查询出库商品信息。"""
        return self.request_api(
            "GET",
            self.GET_GOODS_API.format(goods_code=goods_code),
            headers=headers,
        )
