import importlib.util
from pathlib import Path

import pytest


FUNCTION_FILE = Path(__file__).parents[1] / "appwrite" / "functions" / "paisaflow_finance_api" / "main.py"
spec = importlib.util.spec_from_file_location("paisaflow_finance_api", FUNCTION_FILE)
finance_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(finance_module)
FinanceAPI = finance_module.FinanceAPI
RequestProblem = finance_module.RequestProblem


class FakeFinanceAPI(FinanceAPI):
    def __init__(self):
        self.endpoint = "https://test.example/v1"
        self.database_id = "test-db"
        self.rows = {table: [] for table in finance_module.TABLES}

    def _owned_rows(self, table, user_id, extra_queries=()):
        rows = [row for row in self.rows[table] if row.get("user_id") == user_id]
        for query in extra_queries:
            if 'equal("' not in query:
                continue
            key, encoded = query[7:].split('", ', 1)
            value = __import__("json").loads(encoded[:-1])[0]
            rows = [row for row in rows if (row.get(key) if key != "$id" else row.get("$id")) == value]
        return rows

    def _request(self, method, url, *, params=None, body=None, duplicate_ok=False):
        table = url.split("/tables/")[1].split("/")[0]
        if method == "POST":
            data = dict(body["data"])
            row_id = body["rowId"]
            if data.get("recurrence_id"):
                unique = (data["user_id"], data["recurrence_id"], data["date"])
                if any((r.get("user_id"), r.get("recurrence_id"), r.get("date")) == unique for r in self.rows[table]):
                    if duplicate_ok:
                        return None
                    raise RequestProblem(400, "duplicate")
            row = {"$id": row_id, **data, "$permissions": body["permissions"]}
            self.rows[table].append(row)
            return row
        row_id = url.rsplit("/", 1)[-1]
        row = next((r for r in self.rows[table] if r["$id"] == row_id), None)
        if method == "GET" and row:
            return row
        if method == "PATCH" and row:
            row.update(body["data"])
            return row
        if method == "DELETE" and row:
            self.rows[table].remove(row)
            return {}
        raise RequestProblem(404, "That record could not be found.")


def test_two_users_can_only_read_update_and_delete_their_own_records():
    api = FakeFinanceAPI()
    a_id = api.dispatch("user-a", "add_transaction", {
        "date": "2026-12-01", "amount": "45.00", "category": "Food", "description": "A-private", "kind": "expense"
    })
    b_id = api.dispatch("user-b", "add_transaction", {
        "date": "2026-12-01", "amount": "73.00", "category": "Food", "description": "B-private", "kind": "expense"
    })
    assert [row["description"] for row in api.dispatch("user-a", "list_expenses", {})] == ["A-private"]
    assert [row["description"] for row in api.dispatch("user-b", "list_expenses", {})] == ["B-private"]

    original_a = dict(api._owned_row("expenses", "user-a", a_id))
    with pytest.raises(RequestProblem) as get_error:
        api._owned_row("expenses", "user-b", a_id)
    assert get_error.value.status == 404
    with pytest.raises(RequestProblem) as update_error:
        api.dispatch("user-b", "update_transaction", {
            "id": a_id, "date": "2026-12-02", "amount": "1.00", "category": "Other", "description": "tamper", "kind": "expense"
        })
    assert update_error.value.status == 404
    with pytest.raises(RequestProblem) as delete_error:
        api.dispatch("user-b", "delete_expense", {"id": a_id})
    assert delete_error.value.status == 404
    assert api._owned_row("expenses", "user-a", a_id) == original_a
    assert api._owned_row("expenses", "user-b", b_id)["description"] == "B-private"


def test_forged_owner_permissions_and_unknown_fields_are_rejected():
    api = FakeFinanceAPI()
    with pytest.raises(RequestProblem, match="unsupported field"):
        api.dispatch("user-b", "add_transaction", {
            "date": "2026-12-01", "amount": "1.00", "category": "Food", "kind": "expense",
            "user_id": "user-a",
        })
    with pytest.raises(RequestProblem, match="unsupported field"):
        api.dispatch("user-b", "add_transaction", {
            "date": "2026-12-01", "amount": "1.00", "category": "Food", "kind": "expense",
            "$permissions": ["read(\"user:user-a\")"],
        })
    row_id = api.dispatch("user-b", "add_transaction", {
        "date": "2026-12-01", "amount": "1.00", "category": "Food", "kind": "expense",
    })
    row = api._owned_row("expenses", "user-b", row_id)
    assert row["user_id"] == "user-b"
    assert all('user:user-b' in permission for permission in row["$permissions"])
    assert all('user:user-a' not in permission for permission in row["$permissions"])


def test_recurring_occurrence_is_unique_by_owner_rule_and_date():
    api = FakeFinanceAPI()
    occurrence = {"date": "2026-12-01", "amount_paise": 1200, "category": "Bills",
                  "description": "Internet", "kind": "expense", "recurrence_id": "rule-a"}
    first = api._create("expenses", "user-a", occurrence, duplicate_ok=True)
    second = api._create("expenses", "user-a", occurrence, duplicate_ok=True)
    other_owner = api._create("expenses", "user-b", occurrence, duplicate_ok=True)
    other_date = api._create("expenses", "user-a", {**occurrence, "date": "2026-12-08"}, duplicate_ok=True)
    assert first is not None and second is None
    assert other_owner is not None and other_date is not None
    assert len(api.rows["expenses"]) == 3
