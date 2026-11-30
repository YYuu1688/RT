from __future__ import annotations

import allure
import pytest

from core.assertion import ApiAssert
from core.performance import ApiCategory, assert_response_time_from_response
from fixtures.pda_assertions import PdaAssert
from interface import PdaInterface


@allure.feature("PDA")
@pytest.mark.smoke
class TestPdaPosition:
    @allure.title("PDA·查询库位列表 POST /app/unified/forwarding/hdOffQryPositionList")
    def test_查询库位列表(self, pda_interface: PdaInterface, pda_token: str) -> None:
        response = pda_interface.query_position_list_by_store(token=pda_token)

        ApiAssert.status_code(response, 200)
        assert_response_time_from_response(response, ApiCategory.READ_LIST)
        # PDA 成功码是 errorCode=0，不是 code=200
        ApiAssert.business_code(response, expected=[0], field="errorCode")
        PdaAssert.success(response)
        PdaAssert.position_list(response, require_non_empty=True)
        PdaAssert.position_items(response)
