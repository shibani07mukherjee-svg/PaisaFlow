import sqlite3

import pytest

from expense_tracker import database
from expense_tracker.local_store import LocalStore


@pytest.fixture
def store(tmp_path):
    path = tmp_path / "local-preview.db"
    connection = database.connect(path)
    database.set_budget(connection, "2026-12", "20000")
    connection.close()
    local = LocalStore(path)
    yield local
    local.close()


def test_local_store_reuses_existing_schema_and_finance_operations(store):
    before = store.connection.execute(
        "SELECT type, name, sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY type, name"
    ).fetchall()

    transaction_id = store.add_transaction("2026-12-01", "4500", "Food", "Groceries")
    store.update_transaction(transaction_id, "2026-12-02", "4600", "Food", "Updated", "expense")
    assert store.list_expenses("2026-12")[0]["description"] == "Updated"
    assert store.get_budget("2026-12") == 2_000_000

    store.set_category_budget("2026-12", "Food", "5000")
    assert store.list_category_budgets("2026-12")[0]["amount_paise"] == 500_000

    rule_id = store.create_recurring_rule("2026-12-03", "250", "Bills", "Internet", "weekly")
    assert store.list_recurring_rules()[0]["id"] == rule_id
    assert store.generate_due_transactions("2026-12-03") == 1
    store.set_recurring_active(rule_id, False)

    goal_id = store.create_savings_goal("Trip", "10000", "2000")
    goal = store.list_savings_goals()[0]
    store.update_savings_goal(goal_id, "Trip", "10000", "3000")
    assert store.list_savings_goals()[0]["saved_paise"] == 300_000
    store.delete_savings_goal(goal_id)

    store.delete_expense(transaction_id)
    for row in store.list_expenses("2026-12"):
        store.delete_expense(row["id"])
    assert store.list_expenses("2026-12") == []
    after = store.connection.execute(
        "SELECT type, name, sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY type, name"
    ).fetchall()
    assert [tuple(row) for row in after] == [tuple(row) for row in before]


def test_local_store_refuses_to_create_a_missing_database(tmp_path):
    missing = tmp_path / "must-not-be-created.db"
    with pytest.raises(FileNotFoundError, match="will not create a replacement"):
        LocalStore(missing)
    assert not missing.exists()


def test_local_store_does_not_initialize_or_change_an_existing_schema(tmp_path):
    path = tmp_path / "existing.db"
    raw = sqlite3.connect(path)
    raw.execute(
        "CREATE TABLE expenses (id INTEGER PRIMARY KEY, date TEXT NOT NULL, "
        "amount_paise INTEGER NOT NULL, category TEXT NOT NULL, description TEXT NOT NULL DEFAULT '')"
    )
    raw.execute("INSERT INTO expenses VALUES (7, '2026-12-01', 12345, 'Food', 'Keep this row')")
    raw.commit()
    schema_before = raw.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='expenses'").fetchone()[0]
    raw.close()

    local = LocalStore(path)
    try:
        assert local.list_expenses()[0]["description"] == "Keep this row"
    finally:
        local.close()

    raw = sqlite3.connect(path)
    schema_after = raw.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='expenses'").fetchone()[0]
    row = raw.execute("SELECT id, description FROM expenses WHERE id=7").fetchone()
    raw.close()
    assert schema_after == schema_before
    assert row == (7, "Keep this row")
