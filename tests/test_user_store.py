from types import SimpleNamespace

from expense_tracker.supabase_database import UserStore


class Query:
    def __init__(self, recorder, table):
        self.recorder, self.table_name = recorder, table
        self.filters, self.payload, self.action = [], None, "select"

    def select(self, _columns):
        return self

    def eq(self, key, value):
        self.filters.append((key, value))
        return self

    def order(self, *_args, **_kwargs):
        return self

    def execute(self):
        self.recorder.append((self.table_name, self.action, self.filters, self.payload))
        return SimpleNamespace(data=[{"id": "generated-id"}] if self.action == "insert" else [])

    def insert(self, payload):
        self.action, self.payload = "insert", payload
        return self

    def update(self, payload):
        self.action, self.payload = "update", payload
        return self

    def delete(self):
        self.action = "delete"
        return self


class FakeClient:
    def __init__(self):
        self.calls = []

    def table(self, table):
        return Query(self.calls, table)


def test_reads_and_deletes_are_filtered_by_current_user():
    client = FakeClient()
    store = UserStore(client, "account-a")
    store.list_expenses()
    store.delete_expense("expense-1")
    assert client.calls[0][2] == [("user_id", "account-a")]
    assert ("user_id", "account-a") in client.calls[1][2]
    assert ("id", "expense-1") in client.calls[1][2]


def test_new_transaction_uses_verified_owner_id():
    client = FakeClient()
    store = UserStore(client, "account-b")
    # Record the request without a real network connection.
    query = client.table("expenses")
    query.insert = lambda payload: (setattr(query, "action", "insert"), setattr(query, "payload", payload), query)[2]
    client.table = lambda _table: query
    transaction_id = store.add_transaction("2026-12-01", "25.50", "Food", "Lunch")
    assert transaction_id == "generated-id"
    assert query.payload["user_id"] == "account-b"
    assert query.payload["amount_paise"] == 2550
