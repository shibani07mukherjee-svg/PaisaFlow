import sqlite3

import pytest

from expense_tracker import database
from expense_tracker.logic import budget_status, filter_transactions, goal_progress, next_occurrence


@pytest.fixture
def connection(tmp_path):
    conn = database.connect(tmp_path / "upgraded.db")
    yield conn
    conn.close()


def test_additive_migration_keeps_existing_expense(tmp_path):
    path = tmp_path / "legacy.db"
    old = sqlite3.connect(path)
    old.execute("CREATE TABLE expenses (id INTEGER PRIMARY KEY, date TEXT NOT NULL, amount_paise INTEGER NOT NULL, category TEXT NOT NULL, description TEXT NOT NULL DEFAULT '')")
    old.execute("INSERT INTO expenses VALUES (1, '2025-01-02', 12345, 'Food', 'Existing row')")
    old.commit()
    old.close()
    upgraded = database.connect(path)
    row = database.get_expense(upgraded, 1)
    assert row["description"] == "Existing row"
    assert row["amount_paise"] == 12345
    assert row["kind"] == "expense"
    upgraded.close()


def test_income_and_smart_filters(connection):
    database.add_transaction(connection, "2026-06-01", "50000", "Salary", "June pay", "income")
    database.add_transaction(connection, "2026-06-03", "450", "Food", "Lunch", "expense")
    rows = database.list_expenses(connection)
    result = filter_transactions(rows, query="lun", minimum_paise=40000, maximum_paise=50000)
    assert len(result) == 1 and result[0]["category"] == "Food"
    assert filter_transactions(rows, category="Salary")[0]["kind"] == "income"
    with pytest.raises(ValueError):
        filter_transactions(rows, minimum_paise=500, maximum_paise=400)


def test_category_budgets_and_warning(connection):
    database.set_category_budget(connection, "2026-06", "Food", "1000")
    database.set_category_budget(connection, "2026-06", "Transport", "2000")
    budgets = database.list_category_budgets(connection, "2026-06")
    assert len(budgets) == 2
    assert budget_status(85000, 100000)["warning"] is True
    assert budget_status(100001, 100000)["overspent"] is True
    with pytest.raises(ValueError):
        database.set_category_budget(connection, "2026-06", "Invalid", "100")


def test_recurring_transactions_are_generated_once(connection):
    rule = database.create_recurring_rule(connection, "2026-06-01", "250", "Bills", "Internet", "monthly",
                                           "2026-08-01")
    assert database.generate_due_transactions(connection, "2026-08-01") == 3
    assert database.generate_due_transactions(connection, "2026-08-01") == 0
    rows = database.list_expenses(connection)
    assert len(rows) == 3
    assert {row["recurrence_id"] for row in rows} == {rule}
    assert next_occurrence("2026-01-31", "monthly") == "2026-02-28"
    with pytest.raises(ValueError):
        database.create_recurring_rule(connection, "2026-06-01", "250", "Bills", "", "daily")


def test_savings_goal_create_update_and_delete(connection):
    goal_id = database.create_savings_goal(connection, "Laptop", "80000", "20000", "2027-06-01")
    goal = database.list_savings_goals(connection)[0]
    assert goal["target_paise"] == 8_000_000
    assert goal_progress(goal["saved_paise"], goal["target_paise"]) == 0.25
    database.update_savings_goal(connection, goal_id, "Laptop", "80000", "50000", "2027-06-01")
    assert database.list_savings_goals(connection)[0]["saved_paise"] == 5_000_000
    database.delete_savings_goal(connection, goal_id)
    assert database.list_savings_goals(connection) == []
    with pytest.raises(ValueError):
        goal_progress(0, 0)
