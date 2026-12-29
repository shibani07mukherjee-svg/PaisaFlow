import pytest

from expense_tracker import database


@pytest.fixture
def connection(tmp_path):
    conn = database.connect(tmp_path / "test.db")
    yield conn
    conn.close()


def test_expense_crud_and_persistence(connection, tmp_path):
    expense_id = database.add_expense(connection, "2026-12-01", "4500", "Food", "Lunch")
    assert database.get_expense(connection, expense_id)["amount_paise"] == 450000
    database.update_expense(connection, expense_id, "2026-12-02", "5000", "Shopping", "Updated")
    row = database.get_expense(connection, expense_id)
    assert (row["date"], row["amount_paise"], row["category"]) == ("2026-12-02", 500000, "Shopping")
    connection.close()
    reopened = database.connect(tmp_path / "test.db")
    assert len(database.list_expenses(reopened)) == 1
    database.delete_expense(reopened, expense_id)
    assert database.list_expenses(reopened) == []
    reopened.close()


def test_budget_upsert_and_validation(connection):
    database.set_budget(connection, "2026-12", "20000")
    database.set_budget(connection, "2026-12", "21000")
    assert database.get_budget(connection, "2026-12") == 2_100_000
    with pytest.raises(ValueError):
        database.set_budget(connection, "2026-13", 100)
    with pytest.raises(ValueError):
        database.add_expense(connection, "not-a-date", "10", "Food")
    with pytest.raises(ValueError):
        database.add_expense(connection, "2026-12-01", "-1", "Food")
