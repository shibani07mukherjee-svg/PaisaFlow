"""Isolated, in-memory demo stores seeded from the public sample database."""

import sqlite3

from . import database
from .local_store import LocalStore


class DemoStore(LocalStore):
    """A visitor-local database that disappears when its Streamlit session ends."""

    def __init__(self, *, include_sample_data=True):
        # Streamlit reruns a session on different script threads. Keep this
        # isolated in-memory connection usable across those sequential reruns.
        self.connection = sqlite3.connect(":memory:", check_same_thread=False)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys = ON")
        try:
            database.initialize(self.connection)
            if include_sample_data:
                seed_demo_data(self.connection)
        except Exception:
            self.connection.close()
            raise


def seed_demo_data(connection):
    """Add fictional portfolio examples to one visitor's in-memory database."""
    rows = [
        ("2026-12-02", "450", "Food", "Coffee and breakfast", "expense"),
        ("2026-12-04", "1250", "Transport", "Metro card top-up", "expense"),
        ("2026-12-06", "2800", "Shopping", "Desk supplies", "expense"),
        ("2026-12-08", "600", "Entertainment", "Movie night", "expense"),
        ("2026-12-10", "42000", "Salary", "Monthly pay", "income"),
        ("2026-12-12", "2100", "Bills", "Internet bill", "expense"),
        ("2026-12-14", "950", "Food", "Groceries", "expense"),
    ]
    for row in rows:
        database.add_transaction(connection, *row[:4], kind=row[4])
    database.set_budget(connection, "2026-12", "12000")
    database.set_category_budget(connection, "2026-12", "Food", "2500")
    database.set_category_budget(connection, "2026-12", "Transport", "2000")
    database.create_recurring_rule(connection, "2026-12-20", "899", "Bills", "Streaming", "monthly")
    database.create_savings_goal(connection, "Weekend getaway", "25000", "8500", "2027-06-01")
