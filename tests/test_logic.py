import pytest

from expense_tracker.logic import filter_expenses, summarize_budget, to_paise, validate_date


def test_money_validation_uses_paise():
    assert to_paise("20000.00") == 2_000_000
    assert to_paise("0", allow_zero=True) == 0
    for invalid in ("0", "-1", "abc", "1.001"):
        with pytest.raises(ValueError):
            to_paise(invalid)


def test_date_and_filters():
    assert validate_date("2026-12-01") == "2026-12-01"
    with pytest.raises(ValueError):
        validate_date("2026-02-30")
    rows = [dict(date="2026-12-01", category="Food", amount_paise=450000),
            dict(date="2026-12-03", category="Shopping", amount_paise=350000)]
    assert filter_expenses(rows, category="Food") == rows[:1]
    assert filter_expenses(rows, start_date="2026-12-03") == rows[1:]


def test_budget_summary():
    rows = [dict(amount_paise=value) for value in (450000, 350000, 250000, 200000)]
    assert summarize_budget(rows, 2_000_000) == {
        "total_paise": 1_250_000, "budget_paise": 2_000_000,
        "remaining_paise": 750_000, "overspent": False}
    assert summarize_budget(rows, None)["remaining_paise"] is None
    assert summarize_budget(rows, 1)["overspent"] is True
