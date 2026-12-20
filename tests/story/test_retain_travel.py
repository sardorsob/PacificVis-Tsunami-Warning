import numpy as np
import pytest

from scripts.story.retain_travel import check_field, cohort


def test_exact_missing_cohort() -> None:
    assert set(cohort()) == {
        "usp0008mdk",
        "usp000d3ka",
        "usp000d3mb",
        "usp000dt25",
        "usp000j3mq",
        "usp000jeag",
        "usc000f40j",
        "us10006jbi",
    }


def test_unreachable_and_source_are_distinct() -> None:
    wet = np.array([[True, False, True]])
    check_field(np.array([[0.0, np.inf, np.inf]]), wet, 0, 0)
    for invalid in (
        [0.0, 1.0, np.inf],
        [0.0, np.inf, np.nan],
        [0.0, np.inf, -1.0],
        [1.0, np.inf, 0.0],
        [0.0, np.inf, 0.0],
    ):
        with pytest.raises(ValueError):
            check_field(np.array([invalid]), wet, 0, 0)
