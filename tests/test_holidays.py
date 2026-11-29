from __future__ import annotations

from datetime import date

from dgt.holidays import coverage, is_holiday


def test_national_holidays():
    assert is_holiday(date(2026, 1, 6))
    assert is_holiday(date(2026, 12, 25))
    assert not is_holiday(date(2026, 11, 30))


def test_local_holidays():
    assert is_holiday(date(2026, 5, 2), "Madrid")
    assert is_holiday(date(2026, 9, 11), "Barcelona")
    assert is_holiday(date(2026, 10, 9), "Valencia")
    assert is_holiday(date(2026, 6, 4), "SevillaCartuja")
    assert not is_holiday(date(2026, 5, 2), "Lugo")


def test_regional_holidays():
    assert is_holiday(date(2026, 5, 2), "Madrid")
    assert is_holiday(date(2026, 9, 11), "Barcelona")
    assert is_holiday(date(2026, 2, 28), "SevillaCartuja")
    assert is_holiday(date(2026, 7, 25), "Pontevedra")
    assert is_holiday(date(2026, 10, 9), "Valencia")
    assert not is_holiday(date(2026, 2, 28), "Madrid")


def test_coverage():
    assert coverage("Madrid") == "nacional+regional"
    assert coverage("SevillaCartuja") == "nacional+regional+local"
    assert coverage("Bilbao") == "nacional+regional"
    assert coverage("Lugo") == "nacional"
    assert coverage(None) == "nacional"
