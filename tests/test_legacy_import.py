import sqlite3
from pathlib import Path
from types import SimpleNamespace

from expense_tracker.legacy_import import import_sqlite_records


class TableQuery:
    def __init__(self, client, table):
        self.client, self.table = client, table
        self.filters, self.payload, self.action = [], None, "select"

    def select(self, _columns):
        self.action = "select"
        return self

    def eq(self, key, value):
        self.filters.append((key, value))
        return self

    def limit(self, _count):
        return self

    def insert(self, payload):
        self.action, self.payload = "insert", payload
        return self

    def execute(self):
        rows = self.client.rows.setdefault(self.table, [])
        if self.action == "insert":
            inserted = dict(self.payload)
            inserted["id"] = f"new-{len(rows) + 1}"
            rows.append(inserted)
            return SimpleNamespace(data=[inserted])
        matched = [row for row in rows if all(row.get(key) == value for key, value in self.filters)]
        return SimpleNamespace(data=matched)


class FakeClient:
    def __init__(self):
        self.rows = {}

    def table(self, name):
        return TableQuery(self, name)


def make_legacy_database(path: Path):
    connection = sqlite3.connect(path)
    connection.executescript("""
        CREATE TABLE recurring_rules (id INTEGER PRIMARY KEY, start_date TEXT, next_due TEXT, end_date TEXT,
          amount_paise INTEGER, category TEXT, description TEXT, cadence TEXT, active INTEGER);
        CREATE TABLE expenses (id INTEGER PRIMARY KEY, date TEXT, amount_paise INTEGER, category TEXT,
          description TEXT, kind TEXT, recurrence_id INTEGER);
        CREATE TABLE monthly_budgets (month TEXT PRIMARY KEY, amount_paise INTEGER);
        CREATE TABLE category_budgets (month TEXT, category TEXT, amount_paise INTEGER);
        CREATE TABLE savings_goals (id INTEGER PRIMARY KEY, name TEXT, target_paise INTEGER,
          saved_paise INTEGER, target_date TEXT);
        INSERT INTO recurring_rules VALUES (3, '2026-12-01', '2026-12-08', NULL, 12000, 'Bills', 'Internet', 'weekly', 1);
        INSERT INTO expenses VALUES (8, '2026-12-01', 12000, 'Bills', 'Internet', 'expense', 3);
        INSERT INTO monthly_budgets VALUES ('2026-12', 2000000);
        INSERT INTO category_budgets VALUES ('2026-12', 'Food', 500000);
        INSERT INTO savings_goals VALUES (4, 'Emergency fund', 1000000, 250000, NULL);
    """)
    connection.commit()
    connection.close()


def test_legacy_import_is_owner_scoped_and_safe_to_retry(tmp_path):
    path = tmp_path / "source.db"
    make_legacy_database(path)
    client = FakeClient()
    first = import_sqlite_records(client, "account-a", path)
    second = import_sqlite_records(client, "account-a", path)
    assert first == {"expenses": 1, "monthly_budgets": 1, "category_budgets": 1,
                     "recurring_rules": 1, "savings_goals": 1}
    assert all(amount == 0 for amount in second.values())
    assert client.rows["expenses"][0]["user_id"] == "account-a"
    assert client.rows["expenses"][0]["recurrence_id"] == client.rows["recurring_rules"][0]["id"]
    assert client.rows["monthly_budgets"][0]["amount_paise"] == 2000000
    assert path.exists()
