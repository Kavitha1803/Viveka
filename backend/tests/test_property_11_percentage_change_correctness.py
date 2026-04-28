# Feature: viveka, Property 11: Percentage change correctness
"""
Property 11: Percentage change correctness.

For any (v_orig, v_corr) float pair where v_orig != 0, the computed delta
must equal round((v_corr - v_orig) / abs(v_orig) * 100, 2).

Validates: Requirements 7.2
"""

import math

from hypothesis import given, settings
from hypothesis import strategies as st

from app.services.bias_correction import BiasCorrectionService

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_service = BiasCorrectionService()

# Floats that are finite and non-zero (v_orig must not be zero).
_finite_nonzero = st.floats(
    allow_nan=False,
    allow_infinity=False,
    min_value=-1e15,
    max_value=1e15,
).filter(lambda x: x != 0.0)

_finite = st.floats(
    allow_nan=False,
    allow_infinity=False,
    min_value=-1e15,
    max_value=1e15,
)


# ---------------------------------------------------------------------------
# Property 11 — percentage change formula correctness
# ---------------------------------------------------------------------------

@given(v_orig=_finite_nonzero, v_corr=_finite)
@settings(max_examples=20, deadline=None)
def test_pct_delta_matches_formula(v_orig: float, v_corr: float):
    """
    Property 11 — percentage change correctness:
    For any finite (v_orig, v_corr) pair where v_orig != 0, the value
    returned by _pct_delta must equal
        round((v_corr - v_orig) / abs(v_orig) * 100, 2)

    **Validates: Requirements 7.2**
    """
    result = _service._pct_delta(v_orig, v_corr)

    expected = round((v_corr - v_orig) / abs(v_orig) * 100, 2)

    assert result == expected, (
        f"_pct_delta({v_orig}, {v_corr}) = {result!r}, expected {expected!r}"
    )


# ---------------------------------------------------------------------------
# Edge cases — None inputs and zero v_orig
# ---------------------------------------------------------------------------

def test_pct_delta_returns_none_when_v_orig_is_none():
    """When v_orig is None, _pct_delta must return None."""
    assert _service._pct_delta(None, 1.0) is None


def test_pct_delta_returns_none_when_v_corr_is_none():
    """When v_corr is None, _pct_delta must return None."""
    assert _service._pct_delta(1.0, None) is None


def test_pct_delta_returns_none_when_both_none():
    """When both values are None, _pct_delta must return None."""
    assert _service._pct_delta(None, None) is None


def test_pct_delta_returns_none_when_v_orig_is_zero():
    """When v_orig == 0, _pct_delta must return None (division by zero guard)."""
    assert _service._pct_delta(0.0, 1.0) is None


def test_pct_delta_no_change_returns_zero():
    """When v_orig == v_corr, the percentage change must be 0.0."""
    assert _service._pct_delta(0.5, 0.5) == 0.0


def test_pct_delta_doubling_returns_100():
    """When v_corr is double v_orig, the percentage change must be 100.0."""
    assert _service._pct_delta(0.5, 1.0) == 100.0


def test_pct_delta_halving_returns_minus_50():
    """When v_corr is half of v_orig, the percentage change must be -50.0."""
    assert _service._pct_delta(1.0, 0.5) == -50.0


def test_pct_delta_rounds_to_two_decimal_places():
    """Result must be rounded to exactly two decimal places."""
    result = _service._pct_delta(3.0, 4.0)
    # (4 - 3) / 3 * 100 = 33.333... -> 33.33
    assert result == 33.33
