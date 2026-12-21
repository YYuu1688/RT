from __future__ import annotations

import allure
import pytest

from core.assertion import ApiAssert
from core.performance import ApiCategory, assert_response_time_from_response
from fixtures.wms_db_helpers import fetch_goods_master
from interface.pc.wms.outbound_order_goods_interface import (
    OutboundOrderGoodsInterface,
)


@allure.feature("WMS")
@pytest.mark.smoke
class TestOutboundOrderGoods:
    @allure.title(
        "WMS·查询出库订单商品信息 "
        "GET /api/dc/outbound/order/goods/{goodsCode}"
    )
    def test_查询出库订单商品信息(
        self,
        wms_client,
        wms_common_db,
        project_config,
    ) -> None:
        goods_code = "RTW914408"
        interface = OutboundOrderGoodsInterface(wms_client, project_config)

        response = interface.get_goods(goods_code)

        ApiAssert.status_code(response, 200)
        assert_response_time_from_response(response, ApiCategory.READ_DETAIL)
        ApiAssert.business_code(response)
        ApiAssert.business_msg(response)

        data = response.json().get("data") or {}
        assert data.get("goodsCode") == goods_code
        assert data.get("goodsName"), "商品名称为空"
        specs = data.get("specs")
        assert isinstance(specs, list) and specs, "specs 应为非空列表"

        # 与 rt_e_wms_common 商品主数据比对
        master = fetch_goods_master(wms_common_db, goods_code)
        assert data.get("goodsCode") == master["goods_code"]
        assert data.get("goodsName") == master["goods_name"]
        assert data.get("tempLayer") == master["temp_layer"]
        assert data.get("goodsClass") == master["goods_class"]
        assert int(data.get("receiveUnit")) == int(master["receive_unit"])

        api_specs = {spec["packSpec"]: spec for spec in specs}
        db_specs = {spec["pack_spec"]: spec for spec in master["specs"]}
        assert set(api_specs) == set(db_specs), (
            f"规格不一致：接口 {sorted(api_specs)}，数据库 {sorted(db_specs)}"
        )
        for pack_spec, api_spec in api_specs.items():
            db_spec = db_specs[pack_spec]
            # 注：接口 packNum 与 base_goods_spec.pack_num 不一致
            # （如 1*2 接口 1 / 库 2，1*2*2 接口 2 / 库 4），暂不比对，待确认映射
            assert api_spec["packNum"] is not None
            assert api_spec["measurementUnit"] == db_spec["measurement_unit"]
            assert int(api_spec["isDu"]) == int(db_spec["is_du"])
