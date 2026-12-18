"""Test a specific serialization hypothesis, not units or arrival semantics."""

import numpy as np
import pytest

from scripts.story.check_tsusy_encoding import count_roundtrips


def test_only_positive_finite_values_can_distinguish_the_encodings() -> None:
    seconds = np.array([0.0, 1.234, 16555.6, 86754.4], dtype=np.float32)
    hours = seconds.astype(np.float64) / 3600
    # 3600.0001 lies between representable float32 seconds.
    values = np.r_[hours, np.nan, -np.inf, 3600.0001 / 3600]
    assert count_roundtrips(values) == (4, 3)


def test_empty_support_is_not_agreement() -> None:
    assert count_roundtrips(np.array([0.0, np.nan])) == (0, 0)


def test_unexpected_native_precision_fails_closed() -> None:
    with pytest.raises(ValueError, match="float64"):
        count_roundtrips(np.ones(3, dtype=np.float32))
