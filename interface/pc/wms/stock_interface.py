from __future__ import annotations

import requests

from interface.base_interface import BaseInterface


class StockInterface(BaseInterface):
    """WMS DC 库存查询与调整接口。"""

    GET_STOCK_DATA_API = "/api/v1/inventory/dc/stock/getStockData"
    ADJUST_CREATE_API = "/api/dc/inv/adjust/create"

    def get_stock_data(
        self,
        payload: dict,
        headers: dict[str, str] | None = None,
    ) -> requests.Response:
        """分页查询库存数据。"""
        return self.request_api(
            "POST",
            self.GET_STOCK_DATA_API,
            payload=payload,
            headers=headers,
        )

    def adjust_create(
        self,
        payload: dict,
        headers: dict[str, str] | None = None,
    ) -> requests.Response:
        """创建库存调整单（增加库存）。"""
        return self.request_api(
            "POST",
            self.ADJUST_CREATE_API,
            payload=payload,
            headers=headers,
        )
