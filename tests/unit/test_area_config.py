from __future__ import annotations

import pytest

from core.area_config import area_id, area_name, load_area_config


@pytest.mark.unit
def test_area_mapping_loads_and_resolves_names() -> None:
    areas = load_area_config()

    assert areas == {
        "1": "华东",
        "2": "华北",
        "3": "东北",
        "4": "华中",
        "5": "华南",
    }
    assert area_name(areas, "2") == "华北"
    assert area_id(areas, "华东") == "1"


@pytest.mark.unit
def test_area_mapping_raises_for_unknown_value() -> None:
    areas = load_area_config()

    with pytest.raises(KeyError, match="未知区域编码"):
        area_name(areas, "99")

    with pytest.raises(KeyError, match="未知区域名称"):
        area_id(areas, "不存在的区域")
