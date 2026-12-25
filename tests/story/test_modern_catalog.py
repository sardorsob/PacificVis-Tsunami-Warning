"""Check the educational crosswalk independently of external downloads."""

import json
from typing import Any

import pytest

from scripts.story import modern_catalog as source
from scripts.story.modern_reports import complete


def test_separate_arrival_and_maximum() -> None:
    row = dict(arrDay=4, arrHour=3, maxWaveArrDay=4, maxWaveArrHour=4, maxWaveArrMin=0)
    assert complete(row, "maxWaveArr")
    assert not complete(row, "arr")
    assert complete(dict(row, arrMin=0), "arr")


def test_crosswalk(monkeypatch: pytest.MonkeyPatch) -> None:
    event: dict[str, Any] = dict(
        id=1,
        year=2019,
        month=1,
        day=1,
        hour=0,
        minute=0,
        second=0,
        regionCode=81,
        eventValidity=4,
        causeCode=1,
        eqMagnitude=7,
        latitude=0,
        longitude=-179.99,
        numRunups=1,
    )
    events = [
        event,
        dict(event, id=2, eventValidity=3),
        dict(event, id=3, causeCode=6),
        dict(event, id=4, regionCode=71),
    ]
    us = (
        "id,time,locationSource,status,type,latitude,longitude,mag\n"
        "us1,2019-01-01T00:00:00Z,us,reviewed,earthquake,0,179.99,7\n"
    )
    inputs = {
        "events.json": json.dumps(dict(totalPages=1, totalItems=len(events), items=events)),
        "us.csv": us,
    }
    monkeypatch.setattr(source, "read", inputs.__getitem__)
    assert [r["noaa"] for r in source.catalog()] == ["1"]
    inputs["us.csv"] += us.splitlines(keepends=True)[1].replace("us1", "us2")
    with pytest.raises(ValueError, match="Review match"):
        source.catalog()
    inputs["us.csv"] = us.replace("reviewed", "automatic")
    with pytest.raises(ValueError, match="Review match"):
        source.catalog()
