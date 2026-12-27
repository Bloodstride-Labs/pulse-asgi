"""Unit tests for the CLI timeout seconds validator."""
import argparse
import pytest

from pulse_asgi.__main__ import seconds


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("0.25", 0.25),
        ("1", 1.0),
        ("60.5", 60.5),
    ],
)
def test_seconds_accepts_positive_finite_values(raw, expected):
    assert seconds(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "0",
        "0.0",
        "-0.0",
        "-1",
        "-0.25",
        "nan",
        "NaN",
        "-nan",
        "inf",
        "-inf",
        "Infinity",
        "-Infinity",
    ],
)
def test_seconds_rejects_zero_negative_and_nonfinite_values(raw):
    with pytest.raises(argparse.ArgumentTypeError, match="expected finite positive seconds"):
        seconds(raw)


@pytest.mark.parametrize("raw", ["", "abc"])
def test_seconds_rejects_non_numeric_strings(raw):
    with pytest.raises(ValueError):
        seconds(raw)
