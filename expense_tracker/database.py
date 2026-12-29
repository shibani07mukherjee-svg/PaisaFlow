"""SQLite persistence for expenses and monthly budgets."""

import os
import sqlite3
from pathlib import Path

from .logic import CATEGORIES, to_paise, validate_date, validate_month

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "expenses.db"


def connect(db_path=None):
    path = Path(db_path or os.environ.get("EXPENSE_DB_PATH", DEFAULT_DB_PATH))
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    initialize(connection)
    return connection


def initialize(connection):
    connection.executescript("""
        CREATE TABLE IF NOT EXISTS expenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            amount_paise INTEGER NOT NULL CHECK (amount_paise > 0),
            category TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            kind TEXT NOT NULL DEFAULT 'expense' CHECK (kind IN ('expense', 'income')),
            recurrence_id INTEGER
        );
        CREATE TABLE IF NOT EXISTS monthly_budgets (
            month TEXT PRIMARY KEY,
            amount_paise INTEGER NOT NULL CHECK (amount_paise >= 0)
        );
        CREATE TABLE IF NOT EXISTS category_budgets (
            month TEXT NOT NULL,
            category TEXT NOT NULL,
            amount_paise INTEGER NOT NULL CHECK (amount_paise >= 0),
            PRIMARY KEY (month, category)
        );
        CREATE TABLE IF NOT EXISTS recurring_rules (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            start_date TEXT NOT NULL,
            next_due TEXT NOT NULL,
            end_date TEXT,
            amount_paise INTEGER NOT NULL CHECK (amount_paise > 0),
            category TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            cadence TEXT NOT NULL CHECK (cadence IN ('weekly', 'monthly')),
            active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1))
        );
        CREATE TABLE IF NOT EXISTS savings_goals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            target_paise INTEGER NOT NULL CHECK (target_paise > 0),
            saved_paise INTEGER NOT NULL DEFAULT 0 CHECK (saved_paise >= 0),
            target_date TEXT
        );
    """)
    columns = {row["name"] for row in connection.execute("PRAGMA table_info(expenses)")}
    if "kind" not in columns:
        connection.execute("ALTER TABLE expenses ADD COLUMN kind TEXT NOT NULL DEFAULT 'expense'")
    if "recurrence_id" not in columns:
        connection.execute("ALTER TABLE expenses ADD COLUMN recurrence_id INTEGER")
    connection.execute("CREATE UNIQUE INDEX IF NOT EXISTS unique_recurring_occurrence "
                       "ON expenses(recurrence_id, date) WHERE recurrence_id IS NOT NULL")
    connection.commit()


def _expense_values(expense_date, amount, category, description, kind="expense"):
    valid_date = validate_date(expense_date)
    amount_paise = to_paise(amount)
    if amount_paise <= 0:
        raise ValueError("Expense amount must be greater than zero.")
    if category not in CATEGORIES and kind == "expense":
        raise ValueError("Choose a category from the provided list.")
    if kind not in ("expense", "income"):
        raise ValueError("Transaction type must be income or expense.")
    return valid_date, amount_paise, category, str(description or "").strip(), kind


def add_expense(connection, expense_date, amount, category, description=""):
    values = _expense_values(expense_date, amount, category, description)
    cursor = connection.execute(
        "INSERT INTO expenses (date, amount_paise, category, description, kind) VALUES (?, ?, ?, ?, ?)", values)
    connection.commit()
    return cursor.lastrowid


def add_transaction(connection, expense_date, amount, category, description="", kind="expense", recurrence_id=None):
    values = _expense_values(expense_date, amount, category, description, kind)
    cursor = connection.execute("INSERT INTO expenses(date, amount_paise, category, description, kind, recurrence_id) "
                                "VALUES (?, ?, ?, ?, ?, ?)", (*values, recurrence_id))
    connection.commit()
    return cursor.lastrowid


def update_expense(connection, expense_id, expense_date, amount, category, description=""):
    values = _expense_values(expense_date, amount, category, description)
    cursor = connection.execute(
        "UPDATE expenses SET date=?, amount_paise=?, category=?, description=?, kind=? WHERE id=?",
        (*values, int(expense_id)))
    connection.commit()
    if cursor.rowcount == 0:
        raise ValueError("That expense could not be found.")


def update_transaction(connection, transaction_id, expense_date, amount, category, description, kind):
    values = _expense_values(expense_date, amount, category, description, kind)
    cursor = connection.execute("UPDATE expenses SET date=?, amount_paise=?, category=?, description=?, kind=? "
                                "WHERE id=?", (*values, int(transaction_id)))
    connection.commit()
    if cursor.rowcount == 0:
        raise ValueError("That transaction could not be found.")


def delete_expense(connection, expense_id):
    connection.execute("DELETE FROM expenses WHERE id=?", (int(expense_id),))
    connection.commit()


def list_expenses(connection, month=None):
    if month:
        month = validate_month(month)
        rows = connection.execute(
            "SELECT * FROM expenses WHERE date >= ? AND date < ? ORDER BY date DESC, id DESC",
            (f"{month}-01", _next_month(month))).fetchall()
    else:
        rows = connection.execute("SELECT * FROM expenses ORDER BY date DESC, id DESC").fetchall()
    return [dict(row) for row in rows]


def get_expense(connection, expense_id):
    row = connection.execute("SELECT * FROM expenses WHERE id=?", (int(expense_id),)).fetchone()
    return dict(row) if row else None


def get_budget(connection, month):
    month = validate_month(month)
    row = connection.execute("SELECT amount_paise FROM monthly_budgets WHERE month=?", (month,)).fetchone()
    return int(row[0]) if row else None


def set_budget(connection, month, amount):
    month = validate_month(month)
    amount_paise = to_paise(amount, allow_zero=True)
    if amount_paise < 0:
        raise ValueError("Budget cannot be negative.")
    connection.execute("INSERT INTO monthly_budgets(month, amount_paise) VALUES (?, ?) "
                       "ON CONFLICT(month) DO UPDATE SET amount_paise=excluded.amount_paise",
                       (month, amount_paise))
    connection.commit()


def list_category_budgets(connection, month):
    month = validate_month(month)
    return [dict(row) for row in connection.execute(
        "SELECT * FROM category_budgets WHERE month=? ORDER BY category", (month,)).fetchall()]


def set_category_budget(connection, month, category, amount):
    month = validate_month(month)
    if category not in CATEGORIES:
        raise ValueError("Choose a category from the provided list.")
    amount_paise = to_paise(amount, allow_zero=True)
    connection.execute("INSERT INTO category_budgets(month, category, amount_paise) VALUES (?, ?, ?) "
                       "ON CONFLICT(month, category) DO UPDATE SET amount_paise=excluded.amount_paise",
                       (month, category, amount_paise))
    connection.commit()


def create_recurring_rule(connection, start_date, amount, category, description, cadence, end_date=None):
    start_date = validate_date(start_date)
    end_date = validate_date(end_date) if end_date else None
    if end_date and end_date < start_date:
        raise ValueError("End date must be on or after start date.")
    values = _expense_values(start_date, amount, category, description)
    if cadence not in ("weekly", "monthly"):
        raise ValueError("Choose weekly or monthly recurrence.")
    cursor = connection.execute("INSERT INTO recurring_rules(start_date, next_due, end_date, amount_paise, "
                                "category, description, cadence) VALUES (?, ?, ?, ?, ?, ?, ?)",
                                (start_date, start_date, end_date, values[1], category, values[3], cadence))
    connection.commit()
    return cursor.lastrowid


def list_recurring_rules(connection):
    return [dict(row) for row in connection.execute("SELECT * FROM recurring_rules ORDER BY id DESC").fetchall()]


def set_recurring_active(connection, rule_id, active):
    connection.execute("UPDATE recurring_rules SET active=? WHERE id=?", (int(bool(active)), int(rule_id)))
    connection.commit()


def generate_due_transactions(connection, through_date):
    """Generate scheduled expenses through a date; unique index prevents duplicates."""
    from .logic import next_occurrence

    through_date = validate_date(through_date)
    created = 0
    rules = connection.execute("SELECT * FROM recurring_rules WHERE active=1").fetchall()
    for rule in rules:
        due = rule["next_due"]
        while due <= through_date and (not rule["end_date"] or due <= rule["end_date"]):
            cursor = connection.execute("INSERT OR IGNORE INTO expenses(date, amount_paise, category, description, "
                                        "kind, recurrence_id) VALUES (?, ?, ?, ?, 'expense', ?)",
                                        (due, rule["amount_paise"], rule["category"], rule["description"], rule["id"]))
            created += cursor.rowcount
            due = next_occurrence(due, rule["cadence"])
        if rule["end_date"] and due > rule["end_date"]:
            connection.execute("UPDATE recurring_rules SET active=0, next_due=? WHERE id=?", (due, rule["id"]))
        else:
            connection.execute("UPDATE recurring_rules SET next_due=? WHERE id=?", (due, rule["id"]))
    connection.commit()
    return created


def create_savings_goal(connection, name, target, saved="0", target_date=None):
    name = str(name).strip()
    if not name:
        raise ValueError("Give your savings goal a name.")
    target_paise = to_paise(target)
    saved_paise = to_paise(saved, allow_zero=True)
    valid_target_date = validate_date(target_date) if target_date else None
    cursor = connection.execute("INSERT INTO savings_goals(name, target_paise, saved_paise, target_date) "
                                "VALUES (?, ?, ?, ?)", (name, target_paise, saved_paise, valid_target_date))
    connection.commit()
    return cursor.lastrowid


def list_savings_goals(connection):
    return [dict(row) for row in connection.execute("SELECT * FROM savings_goals ORDER BY id DESC").fetchall()]


def update_savings_goal(connection, goal_id, name, target, saved, target_date=None):
    name = str(name).strip()
    if not name:
        raise ValueError("Give your savings goal a name.")
    target_paise = to_paise(target)
    saved_paise = to_paise(saved, allow_zero=True)
    valid_target_date = validate_date(target_date) if target_date else None
    cursor = connection.execute("UPDATE savings_goals SET name=?, target_paise=?, saved_paise=?, target_date=? "
                                "WHERE id=?", (name, target_paise, saved_paise, valid_target_date, int(goal_id)))
    connection.commit()
    if cursor.rowcount == 0:
        raise ValueError("That savings goal could not be found.")


def delete_savings_goal(connection, goal_id):
    connection.execute("DELETE FROM savings_goals WHERE id=?", (int(goal_id),))
    connection.commit()


def _next_month(month):
    year, number = map(int, month.split("-"))
    return f"{year + (number == 12):04d}-{1 if number == 12 else number + 1:02d}-01"
