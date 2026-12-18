"""Fixed background eligibility and separate flag sensitivity."""

import json
from datetime import UTC, datetime, timedelta

from scripts.story.audit_pacific_residuals import parse_product, residual_window
from scripts.story.check_residual_background import (
    background_stats,
    compare_to_background,
    flagged_diagnostic,
)
from scripts.story.screen_pacific_observations import Row


def test_background_uses_at_least_24_passing_pre_blocks() -> None:
    passing: list[Row] = [
        dict(support_pass=True, residual_median_m=i / 100, residual_mad_m=0.02) for i in range(24)
    ]
    failed: Row = dict(support_pass=False, residual_median_m=None, residual_mad_m=None)
    held = background_stats([*passing[:23], *[failed] * 5])
    supported = background_stats([*passing, *[failed] * 4])
    post: Row = dict(support_pass=True, residual_median_m=0.3, residual_mad_m=0.01)
    assert held["background_eligible"] is False
    assert held["pre_median_center_m"] is None
    assert compare_to_background(post, held)["median_vs_pre_range"] == "held"
    assert supported["longest_pre_supported_run_blocks"] == 24
    assert supported["longest_pre_unsupported_run_blocks"] == 4
    assert compare_to_background(post, supported)["median_vs_pre_range"] == "above"
    assert compare_to_background(post, supported)["mad_vs_pre_range"] == "below"
    # Equal decimal values can differ after subtracting tides in floating point.
    boundary: Row = dict(
        support_pass=True, residual_median_m=0.23 + 1e-16, residual_mad_m=0.02 - 1e-16
    )
    result = compare_to_background(boundary, supported)
    assert result["mad_vs_pre_range"] == result["median_vs_pre_range"] == "within"


def test_flag_diagnostic_admits_only_explicit_flags_on_verified_rows() -> None:
    native = [
        {"t": "2012-01-01 00:06", "v": "1", "q": "v", "f": "0,0,0,1"},
        {"t": "2012-01-01 00:12", "v": "1", "q": "p", "f": "0,0,0,1"},
        {"t": "2012-01-01 00:18", "v": "1", "q": "v"},
        {"t": "2012-01-01 00:24", "v": "1", "q": "v", "f": "0,0,0,0"},
    ]
    source = json.dumps({"metadata": {"id": "1234567"}, "data": native}).encode()
    pred = json.dumps({"predictions": [{"t": row["t"], "v": "0"} for row in native]}).encode()
    begin = datetime(2012, 1, 1, tzinfo=UTC)
    end = begin + timedelta(hours=6)
    predicted = parse_product(pred, "1234567", "predictions")
    strict = residual_window(parse_product(source, "1234567", "water_level"), predicted, begin, end)
    diagnostic = residual_window(flagged_diagnostic(source, "1234567"), predicted, begin, end)
    assert strict["matched_slots"] == 1
    assert diagnostic["matched_slots"] == 2
    assert not strict["support_pass"] and not diagnostic["support_pass"]
