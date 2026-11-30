from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pytest

from fixtures.api_helpers import require_detail_record, require_first_id


@dataclass
class DummyResponse:
    status_code: int
    payload: dict[str, Any]

    @property
    def text(self) -> str:
        return str(self.payload)

    def json(self) -> dict[str, Any]:
        return self.payload


@pytest.mark.unit
def test_require_first_id_returns_first_entity_id() -> None:
    response = DummyResponse(200, {"code": 200, "data": {"list": [{"id": 7}]}})

    assert require_first_id(response, skip_label="测试数据") == 7


@pytest.mark.unit
def test_require_first_id_skips_when_list_empty() -> None:
    response = DummyResponse(200, {"code": 200, "data": {"list": []}})

    with pytest.raises(pytest.skip.Exception, match="环境中无可用测试数据"):
        require_first_id(response, skip_label="测试数据")


@pytest.mark.unit
def test_require_detail_record_returns_data_object() -> None:
    response = DummyResponse(200, {"code": 200, "data": {"id": 3, "name": "demo"}})

    assert require_detail_record(response, skip_label="测试数据") == {"id": 3, "name": "demo"}
