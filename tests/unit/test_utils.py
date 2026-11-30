from __future__ import annotations

import pytest

from core.utils import extract_entities, extract_json_path, find_values_by_key


@pytest.mark.unit
def test_extract_json_path_supports_nested_dict_and_list():
    payload = {"data": {"rows": [{"id": 1}, {"id": 2}]}}

    assert extract_json_path(payload, "data.rows.1.id") == 2
    assert extract_json_path(payload, "data.rows.3.id", default="missing") == "missing"


@pytest.mark.unit
def test_extract_entities_and_find_values_by_key():
    payload = {"resultData": {"entities": [{"id": 1}, "invalid", {"id": 2}]}}

    assert extract_entities(payload) == [{"id": 1}, {"id": 2}]
    assert find_values_by_key(payload, "id") == [1, 2]
