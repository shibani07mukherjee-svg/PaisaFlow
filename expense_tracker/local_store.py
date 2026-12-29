"""SQLite-backed adapter for the existing local preview.

This adapter deliberately opens an existing database in read/write mode without
running schema initialization. It delegates all finance operations to the
project's established SQLite functions.
"""

import sqlite3
from pathlib import Path

from . import database


class LocalStore:
    def __init__(self, db_path=None):
        self.db_path = Path(db_path or database.DEFAULT_DB_PATH)
        if not self.db_path.is_file():
            raise FileNotFoundError(
                f"The existing SQLite database was not found: {self.db_path}. "
                "Local preview will not create a replacement database."
            )
        self.connection = sqlite3.connect(self.db_path)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys = ON")

    def close(self):
        self.connection.close()

    def list_expenses(self, month=None):
        return database.list_expenses(self.connection, month)

    def add_transaction(self, expense_date, amount, category, description="", kind="expense", recurrence_id=None):
        return database.add_transaction(
            self.connection, expense_date, amount, category, description, kind, recurrence_id
        )

    def update_transaction(self, transaction_id, expense_date, amount, category, description, kind):
        return database.update_transaction(
            self.connection, transaction_id, expense_date, amount, category, description, kind
        )

    def delete_expense(self, transaction_id):
        return database.delete_expense(self.connection, transaction_id)

    def get_budget(self, month):
        return database.get_budget(self.connection, month)

    def set_budget(self, month, amount):
        return database.set_budget(self.connection, month, amount)

    def list_category_budgets(self, month):
        return database.list_category_budgets(self.connection, month)

    def set_category_budget(self, month, category, amount):
        return database.set_category_budget(self.connection, month, category, amount)

    def create_recurring_rule(self, start_date, amount, category, description, cadence, end_date=None):
        return database.create_recurring_rule(
            self.connection, start_date, amount, category, description, cadence, end_date
        )

    def list_recurring_rules(self):
        return database.list_recurring_rules(self.connection)

    def set_recurring_active(self, rule_id, active):
        return database.set_recurring_active(self.connection, rule_id, active)

    def generate_due_transactions(self, through_date):
        return database.generate_due_transactions(self.connection, through_date)

    def create_savings_goal(self, name, target, saved="0", target_date=None):
        return database.create_savings_goal(self.connection, name, target, saved, target_date)

    def list_savings_goals(self):
        return database.list_savings_goals(self.connection)

    def update_savings_goal(self, goal_id, name, target, saved, target_date=None):
        return database.update_savings_goal(
            self.connection, goal_id, name, target, saved, target_date
        )

    def delete_savings_goal(self, goal_id):
        return database.delete_savings_goal(self.connection, goal_id)
