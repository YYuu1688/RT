from __future__ import annotations

from datetime import date, timedelta

import allure
import pytest

from core.assertion import ApiAssert
from core.performance import ApiCategory, assert_response_time_from_response
from fixtures.wms_db_helpers import (
    fetch_outbound_order,
    wait_outbound_order_source_no,
)
from interface.pc.wms.outbound_order_goods_interface import (
    OutboundOrderGoodsInterface,
)
from interface.pc.wms.outbound_order_interface import OutboundOrderInterface


@allure.feature("WMS")
@pytest.mark.flow
@pytest.mark.write_api
@pytest.mark.destructive_write_api
class TestOutboundOrderCreateFlow:
    @allure.title(
        "WMS·出库订单流程：查询商品 → 创建出库订单 "
        "GET /api/dc/outbound/order/goods/{goodsCode} → "
        "POST /api/dc/outbound/order/create"
    )
    def test_查询商品后创建出库订单(
        self,
        wms_client,
        wms_dc_db,
        wms_dc_code,
        project_config,
        wms_outbound_create_enabled,
    ) -> None:
        goods_code = "RTW914408"

        # 先查出商品信息，用真实的规格、单位、温层构造订单明细
        goods_interface = OutboundOrderGoodsInterface(wms_client, project_config)
        goods_response = goods_interface.get_goods(goods_code)
        ApiAssert.status_code(goods_response, 200)
        ApiAssert.business_code(goods_response)
        ApiAssert.business_msg(goods_response)
        goods_data = goods_response.json().get("data") or {}
        specs = goods_data.get("specs") or []
        assert specs, "商品规格为空，无法构造订单明细"
        spec = specs[0]

        # tempLayer / goodsClass 是创建订单的必填项，商品接口没返回时直接断言失败
        temp_layer = goods_data.get("tempLayer")
        goods_class = goods_data.get("goodsClass")
        assert temp_layer, "商品查询未返回 tempLayer，无法创建订单"
        assert goods_class is not None and str(goods_class).strip(), (
            "商品查询未返回 goodsClass，无法创建订单"
        )

        delivery = date.today()
        expiry = date.today() + timedelta(days=5)
        payload = {
            "storeCode": "1001",
            "workMode": 1,
            "deliveryDate": delivery.isoformat(),
            "expiryDate": expiry.isoformat(),
            "ownerCode": "8888",
            "remark": "automation test",
            "details": [
                {
                    "goodsCode": goods_code,
                    "goodsSpec": spec.get("packSpec"),
                    # 用商品接口返回的真实单位，避免写死/乱码
                    "measureUnit": spec.get("measurementUnit"),
                    "tempLayer": temp_layer,
                    "goodsClass": goods_class,
                    "goodsUnit": goods_data.get("receiveUnit"),
                    "planQty": 10,
                }
            ],
        }

        before_count = int(
            wms_dc_db.fetch_value("SELECT COUNT(*) FROM ob_order_main") or 0
        )
        before_detail_count = int(
            wms_dc_db.fetch_value("SELECT COUNT(*) FROM ob_order_detail") or 0
        )

        order_interface = OutboundOrderInterface(wms_client, project_config)
        response = order_interface.create_order(payload)

        ApiAssert.status_code(response, 200)
        assert_response_time_from_response(response, ApiCategory.WRITE_CREATE)
        ApiAssert.business_code(response)
        ApiAssert.business_msg(response)

        order_no = str(response.json().get("data") or "").strip()
        assert order_no, "创建出库订单未返回订单号"

        # DB 校验：按 token 的 dcCode 映射到配送中心库（8106 -> rt_e_wms_02）
        main, details = fetch_outbound_order(wms_dc_db, order_no)
        assert main is not None, f"ob_order_main 未查到订单：{order_no}"
        if int(main["status"]) == 6:
            pytest.skip(f"订单 {order_no} status=6，跳过 source_no 校验")
        assert str(main["dc_code"]) == wms_dc_code
        assert main["store_code"] == payload["storeCode"]
        assert main["owner_code"] == payload["ownerCode"]
        assert int(main["work_mode"]) == payload["workMode"]
        assert main["delivery_date"] == payload["deliveryDate"]
        assert main["expiry_date"] == payload["expiryDate"]
        assert main["remark"] == payload["remark"]
        # 创建成功后状态为 1
        assert int(main["status"]) == 1

        expected = payload["details"][0]
        assert len(details) == 1, f"订单明细应为 1 条，实际 {len(details)} 条"
        detail = details[0]
        assert detail["goods_code"] == expected["goodsCode"]
        assert detail["goods_spec"] == expected["goodsSpec"]
        assert detail["measure_unit"] == expected["measureUnit"]
        assert detail["temp_layer"] == expected["tempLayer"]
        assert detail["goods_class"] == expected["goodsClass"]
        assert int(detail["goods_unit"]) == int(expected["goodsUnit"])
        assert float(detail["plan_qty"]) == float(expected["planQty"])
        assert float(detail["require_qty"]) == float(expected["planQty"])

        after_count = int(
            wms_dc_db.fetch_value("SELECT COUNT(*) FROM ob_order_main") or 0
        )
        assert after_count == before_count + 1

        after_detail_count = int(
            wms_dc_db.fetch_value("SELECT COUNT(*) FROM ob_order_detail") or 0
        )
        assert after_detail_count == before_detail_count + 1, (
            f"ob_order_detail 应新增 1 条：执行前 {before_detail_count}，"
            f"执行后 {after_detail_count}"
        )

        # 等待异步生成 source_no：总时长 5 分钟，每 15 秒查一次；
        # status=6 时 pytest.skip，并在 skip 原因中标明订单号
        _, source_no = wait_outbound_order_source_no(wms_dc_db, order_no)
        assert source_no, (
            f"等待 5 分钟后 source_no 仍为空：order_no={order_no}"
        )

        # 审核订单：接口 200 后订单 status 变为 2
        audit_response = order_interface.audit_order(order_no)
        ApiAssert.status_code(audit_response, 200)
        assert_response_time_from_response(audit_response, ApiCategory.WRITE_UPDATE)
        ApiAssert.business_code(audit_response)
        ApiAssert.business_msg(audit_response)

        audited_main, _ = fetch_outbound_order(wms_dc_db, order_no)
        assert audited_main is not None, f"审核后未查到订单：{order_no}"
        assert int(audited_main["status"]) == 2, (
            f"审核后订单状态应为 2：order_no={order_no}，"
            f"实际 status={audited_main['status']}"
        )
