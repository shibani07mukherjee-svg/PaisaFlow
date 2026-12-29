"""Validation and calculations for the expense tracker."""

from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

CATEGORIES = ("Food", "Transport", "Shopping", "Bills", "Entertainment", "Other")


def to_paise(value, *, allow_zero=False):
    """Convert a rupee value to integer paise without float rounding."""
    try:
        amount = Decimal(str(value).strip())
    except (InvalidOperation, ValueError, AttributeError):
        raise ValueError("Enter a valid amount in rupees.") from None
    if not amount.is_finite() or amount < 0 or (amount == 0 and not allow_zero):
        qualifier = "zero or greater" if allow_zero else "greater than zero"
        raise ValueError(f"Amount must be {qualifier}.")
    rounded = amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if rounded != amount:
        raise ValueError("Amounts can have at most two decimal places.")
    return int(rounded * 100)


def validate_date(value):
    try:
        parsed = date.fromisoformat(str(value))
    except (TypeError, ValueError):
        raise ValueError("Enter a valid date.") from None
    if parsed.isoformat() != str(value):
        raise ValueError("Enter a valid date in YYYY-MM-DD format.")
    return parsed.isoformat()


def validate_month(value):
    try:
        parsed = date.fromisoformat(f"{value}-01")
    except (TypeError, ValueError):
        raise ValueError("Choose a valid calendar month.") from None
    if parsed.strftime("%Y-%m") != str(value):
        raise ValueError("Choose a valid calendar month.")
    return str(value)


def summarize_budget(expenses, budget_paise):
    total = sum(int(row["amount_paise"]) for row in expenses)
    return {"total_paise": total, "budget_paise": budget_paise,
            "remaining_paise": None if budget_paise is None else budget_paise - total,
            "overspent": budget_paise is not None and total > budget_paise}


def filter_expenses(expenses, start_date=None, end_date=None, category=None):
    if start_date:
        start_date = validate_date(start_date)
    if end_date:
        end_date = validate_date(end_date)
    if start_date and end_date and start_date > end_date:
        raise ValueError("Start date must be on or before end date.")
    return [row for row in expenses
            if (not start_date or row["date"] >= start_date)
            and (not end_date or row["date"] <= end_date)
            and (not category or row["category"] == category)]


def filter_transactions(transactions, *, query="", start_date=None, end_date=None,
                        category=None, minimum_paise=None, maximum_paise=None):
    """Filter records by text, date, category, and paise amount bounds."""
    rows = filter_expenses(transactions, start_date, end_date, category)
    if minimum_paise is not None and maximum_paise is not None and minimum_paise > maximum_paise:
        raise ValueError("Minimum amount must not exceed maximum amount.")
    needle = query.strip().casefold()
    return [row for row in rows
            if (not needle or needle in " ".join(str(row.get(key, "")) for key in
                                                  ("date", "category", "description", "kind")).casefold())
            and (minimum_paise is None or row["amount_paise"] >= minimum_paise)
            and (maximum_paise is None or row["amount_paise"] <= maximum_paise)]


def sum_paise(rows):
    return sum(int(row["amount_paise"]) for row in rows)


def budget_status(spent_paise, budget_paise, warning_ratio=0.8):
    if budget_paise is None:
        return {"ratio": None, "warning": False, "overspent": False}
    ratio = spent_paise / budget_paise if budget_paise else (1.0 if spent_paise else 0.0)
    return {"ratio": ratio, "warning": ratio >= warning_ratio, "overspent": spent_paise > budget_paise}


def next_occurrence(current, cadence):
    """Return the next weekly or monthly date, clamping month ends safely."""
    from calendar import monthrange
    from datetime import timedelta

    day = date.fromisoformat(validate_date(current))
    if cadence == "weekly":
        return (day + timedelta(days=7)).isoformat()
    if cadence == "monthly":
        year, month = day.year, day.month + 1
        if month > 12:
            year, month = year + 1, 1
        return date(year, month, min(day.day, monthrange(year, month)[1])).isoformat()
    raise ValueError("Choose weekly or monthly recurrence.")


def goal_progress(saved_paise, target_paise):
    if target_paise <= 0:
        raise ValueError("Goal target must be greater than zero.")
    return min(saved_paise / target_paise, 1.0)
