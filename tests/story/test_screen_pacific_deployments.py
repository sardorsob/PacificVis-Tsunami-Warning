import json
from datetime import date

from scripts.story.screen_pacific_deployments import Deployment, screen_day


def test_same_wmo_deployments_stay_distinct_and_boundaries_are_not_inside() -> None:
    day = date(2012, 8, 27)
    first, last = date(2012, 8, 26), date(2012, 8, 28)
    result = screen_day(
        day,
        [
            Deployment("deployment-2", "01234", "report_15min", first, last),
            Deployment("deployment-1", "01234", "report_15sec", first, last),
            Deployment("departure", "21234", "report_15sec", first, day),
            Deployment("arrival", "31234", "report_15min", day, last),
            Deployment("older", "41234", "report_15min", date(2009, 1, 1), first),
        ],
    )
    assert result["strict_inside_count"] == result["boundary_only_count"] == 2
    assert (
        result["strict_inside_report_15min_count"]
        == result["strict_inside_report_15sec_count"]
        == 1
    )
    assert (
        result["boundary_only_report_15min_count"]
        == result["boundary_only_report_15sec_count"]
        == 1
    )
    inside = json.loads(str(result["strict_inside_candidates_json"]))
    boundary = json.loads(str(result["boundary_only_candidates_json"]))
    assert [(row["id"], row["group"]) for row in inside] == [
        ("deployment-1", "01234"),
        ("deployment-2", "01234"),
    ]
    assert [(row["id"], row["relation"]) for row in boundary] == [
        ("arrival", "start_day"),
        ("departure", "end_day"),
    ]
