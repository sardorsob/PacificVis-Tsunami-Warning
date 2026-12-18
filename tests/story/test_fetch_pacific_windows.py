"""Freeze request scope and time convention before retrieving historical records."""

from urllib.parse import parse_qs, urlsplit

import pytest

from scripts.story.fetch_pacific_windows import request_url, seven


def test_exact_windows_and_predictions() -> None:
    keys = seven()
    assert len(keys) == 7
    k = next(k for k in keys if k[1] == "1612480")
    query = parse_qs(urlsplit(request_url(*k, "predictions")).query)
    assert query["begin_date"] == ["20121027 21:04"]
    assert query["end_date"] == ["20121029 09:04"]
    assert query["time_zone"] == ["gmt"] and query["interval"] == ["6"]
    assert query["datum"] == ["MLLW"] and query["units"] == ["metric"]
    with pytest.raises(ValueError):
        request_url(k[0], "unknown", k[2], "water_level")
    with pytest.raises(ValueError):
        request_url(*k, "forecast")
    assert "datum=STND" in request_url(*k, "water_level", "STND")
    with pytest.raises(ValueError):
        request_url(*k, "predictions", "STND")
