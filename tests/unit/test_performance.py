from __future__ import annotations

import pytest

from core.performance import ApiCategory, assert_response_time


@pytest.mark.unit
def test_response_time_passes_within_ideal() -> None:
    result = assert_response_time(ApiCategory.READ_LIST, 1800)

    assert result.status == "pass"
    assert result.ideal_ms == 2000
    assert result.hard_ms == 5000


@pytest.mark.unit
def test_response_time_warns_between_ideal_and_hard() -> None:
    with pytest.warns(RuntimeWarning, match="超过理想值"):
        result = assert_response_time(ApiCategory.READ_LIST, 3500)

    assert result.status == "warn"


@pytest.mark.unit
def test_response_time_fails_above_hard_limit() -> None:
    with pytest.raises(AssertionError, match="超过绝对上限"):
        assert_response_time(ApiCategory.READ_LIST, 6000)


@pytest.mark.unit
def test_response_time_supports_multiplier_for_special_scenario() -> None:
    result = assert_response_time(
        ApiCategory.READ_LIST,
        3500,
        multiplier=2.0,
        scenario="深度分页",
    )

    assert result.status == "pass"
    assert result.ideal_ms == 4000
    assert result.hard_ms == 10000


@pytest.mark.unit
def test_async_trigger_has_no_ideal_buffer() -> None:
    assert_response_time(ApiCategory.ASYNC_TRIGGER, 200)

    with pytest.raises(AssertionError, match="超过绝对上限"):
        assert_response_time(ApiCategory.ASYNC_TRIGGER, 201)
