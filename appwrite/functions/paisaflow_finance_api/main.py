"""Authenticated PaisaFlow finance API for Appwrite Functions.

The Function runtime supplies a short-lived API key with rows.read/rows.write
scopes. It is used only here. Every operation verifies the invoking user's JWT,
derives ownership from Appwrite, and scopes every row lookup to that user.
"""

import calendar
import json
import os
import uuid
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

import requests


TABLES = {"expenses", "monthly_budgets", "category_budgets", "recurring_rules", "savings_goals"}
CATEGORIES = {"Food", "Transport", "Shopping", "Bills", "Entertainment", "Other"}
MAX_PAGE_SIZE = 100


class RequestProblem(Exception):
    def __init__(self, status, message):
        self.status = status
        self.message = message


def _amount_paise(value, allow_zero=False):
    try:
        amount = Decimal(str(value).strip())
    except (InvalidOperation, ValueError, AttributeError):
        raise RequestProblem(400, "Enter a valid amount.") from None
    if not amount.is_finite() or amount < 0 or (amount == 0 and not allow_zero):
        raise RequestProblem(400, "Amount is outside the allowed range.")
    rounded = amount.quantize(Decimal("0.01"))
    if rounded != amount:
        raise RequestProblem(400, "Amounts can have at most two decimal places.")
    return int(rounded * 100)


def _valid_date(value, optional=False):
    if optional and not value:
        return None
    try:
        parsed = date.fromisoformat(str(value))
    except (TypeError, ValueError):
        raise RequestProblem(400, "Enter a valid date.") from None
    if parsed.isoformat() != str(value):
        raise RequestProblem(400, "Enter a date in YYYY-MM-DD format.")
    return parsed.isoformat()


def _valid_month(value):
    try:
        parsed = date.fromisoformat(f"{value}-01")
    except (TypeError, ValueError):
        raise RequestProblem(400, "Choose a month in YYYY-MM format.") from None
    if parsed.strftime("%Y-%m") != str(value):
        raise RequestProblem(400, "Choose a month in YYYY-MM format.")
    return str(value)


def _next_occurrence(current, cadence):
    current_date = date.fromisoformat(current)
    if cadence == "weekly":
        return (current_date + timedelta(days=7)).isoformat()
    if cadence == "monthly":
        year, month = current_date.year, current_date.month + 1
        if month > 12:
            year, month = year + 1, 1
        return date(year, month, min(current_date.day, calendar.monthrange(year, month)[1])).isoformat()
    raise RequestProblem(400, "Choose a weekly or monthly schedule.")


class FinanceAPI:
    OPERATION_FIELDS = {
        "list_expenses": {"month"},
        "add_transaction": {"date", "amount", "category", "description", "kind", "recurrence_id"},
        "update_transaction": {"id", "date", "amount", "category", "description", "kind"},
        "delete_expense": {"id"},
        "get_budget": {"month"},
        "set_budget": {"month", "amount"},
        "list_category_budgets": {"month"},
        "set_category_budget": {"month", "category", "amount"},
        "create_recurring_rule": {"start_date", "amount", "category", "description", "cadence", "end_date"},
        "list_recurring_rules": set(),
        "set_recurring_active": {"id", "active"},
        "generate_due_transactions": {"through_date"},
        "create_savings_goal": {"name", "target", "saved", "target_date"},
        "list_savings_goals": set(),
        "update_savings_goal": {"id", "name", "target", "saved", "target_date"},
        "delete_savings_goal": {"id"},
    }

    def __init__(self, endpoint, project_id, database_id, api_key, http=requests):
        self.endpoint = endpoint.rstrip("/")
        self.project_id = project_id
        self.database_id = database_id
        self.api_key = api_key
        self.http = http

    def _url(self, table):
        if table not in TABLES:
            raise RequestProblem(400, "Unknown finance table.")
        return f"{self.endpoint}/tablesdb/{self.database_id}/tables/{table}/rows"

    def _request(self, method, url, *, params=None, body=None, duplicate_ok=False):
        try:
            response = self.http.request(method, url,
                headers={"X-Appwrite-Project": self.project_id, "X-Appwrite-Key": self.api_key},
                params=params, json=body, timeout=15)
        except requests.RequestException:
            raise RequestProblem(503, "The finance service is temporarily unavailable.") from None
        if duplicate_ok and response.status_code == 409:
            return None
        if not 200 <= response.status_code < 300:
            raise RequestProblem(404 if response.status_code == 404 else 400 if response.status_code in (400, 409) else 503,
                                 "That record could not be found." if response.status_code == 404 else
                                 "The finance request could not be completed.")
        if response.content:
            try:
                return response.json()
            except ValueError:
                raise RequestProblem(503, "The finance service returned an unreadable response.") from None
        return {}

    @staticmethod
    def _query_equal(key, value):
        return f'equal("{key}", {json.dumps([value])})'

    def _owned_rows(self, table, user_id, extra_queries=()):
        url = self._url(table)
        query_base = [self._query_equal("user_id", user_id), *extra_queries, "orderAsc(\"$id\")"]
        rows, cursor = [], None
        while True:
            queries = [*query_base, f"limit({MAX_PAGE_SIZE})"]
            if cursor:
                queries.append(f"cursorAfter({json.dumps(cursor)})")
            result = self._request("GET", url, params=[("queries[]", item) for item in queries])
            page = result.get("rows", [])
            rows.extend(page)
            if len(page) < MAX_PAGE_SIZE:
                break
            cursor = page[-1].get("$id")
            if not cursor:
                raise RequestProblem(503, "The finance service returned an incomplete page.")
        return rows

    def _owned_row(self, table, user_id, row_id):
        if not row_id:
            raise RequestProblem(404, "That record could not be found.")
        try:
            row = self._request("GET", f"{self._url(table)}/{row_id}")
        except RequestProblem as error:
            if error.status == 404:
                raise RequestProblem(404, "That record could not be found.") from None
            raise
        if row.get("user_id") != user_id:
            raise RequestProblem(404, "That record could not be found.")
        return row

    def _create(self, table, user_id, data, *, duplicate_ok=False):
        safe = dict(data)
        safe["user_id"] = user_id
        permissions = [f'read("user:{user_id}")', f'update("user:{user_id}")', f'delete("user:{user_id}")']
        created = self._request("POST", self._url(table), body={
            "rowId": uuid.uuid4().hex, "data": safe, "permissions": permissions,
        }, duplicate_ok=duplicate_ok)
        return created

    def _update(self, table, user_id, row_id, values):
        row = self._owned_row(table, user_id, row_id)
        # Ownership and row permissions are deliberately excluded from updates.
        safe_values = {key: value for key, value in values.items() if key not in {"user_id", "$permissions"}}
        return self._request("PATCH", f"{self._url(table)}/{row['$id']}",
                             body={"data": safe_values})

    def _delete(self, table, user_id, row_id):
        row = self._owned_row(table, user_id, row_id)
        self._request("DELETE", f"{self._url(table)}/{row['$id']}")
        return True

    def dispatch(self, user_id, operation, params):
        if not isinstance(params, dict) or not isinstance(operation, str):
            raise RequestProblem(400, "Invalid request.")
        if operation not in self.OPERATION_FIELDS:
            raise RequestProblem(400, "Unknown finance operation.")
        if set(params) - self.OPERATION_FIELDS[operation]:
            raise RequestProblem(400, "The request contains an unsupported field.")
        handler = getattr(self, f"op_{operation}", None)
        if handler is None:
            raise RequestProblem(400, "Unknown finance operation.")
        return handler(user_id, params)

    def op_list_expenses(self, user_id, p):
        rows = self._owned_rows("expenses", user_id)
        month = p.get("month")
        if month:
            month = _valid_month(month)
            rows = [r for r in rows if str(r.get("date", "")).startswith(month + "-")]
        return [_public_row(row) for row in rows]

    def op_add_transaction(self, user_id, p):
        values = _transaction_values(p)
        recurrence_id = p.get("recurrence_id")
        if recurrence_id:
            self._owned_row("recurring_rules", user_id, str(recurrence_id))
            values["recurrence_id"] = str(recurrence_id)
        row = self._create("expenses", user_id, values)
        return row.get("$id")

    def op_update_transaction(self, user_id, p):
        values = _transaction_values(p)
        self._update("expenses", user_id, str(p.get("id", "")), values)
        return True

    def op_delete_expense(self, user_id, p):
        return self._delete("expenses", user_id, str(p.get("id", "")))

    def op_get_budget(self, user_id, p):
        month = _valid_month(p.get("month"))
        rows = self._owned_rows("monthly_budgets", user_id, [self._query_equal("month", month)])
        return int(rows[0]["amount_paise"]) if rows else None

    def op_set_budget(self, user_id, p):
        month = _valid_month(p.get("month"))
        amount = _amount_paise(p.get("amount"), allow_zero=True)
        rows = self._owned_rows("monthly_budgets", user_id, [self._query_equal("month", month)])
        if rows:
            self._update("monthly_budgets", user_id, rows[0]["$id"], {"amount_paise": amount})
        else:
            self._create("monthly_budgets", user_id, {"month": month, "amount_paise": amount})
        return True

    def op_list_category_budgets(self, user_id, p):
        month = _valid_month(p.get("month"))
        return [_public_row(row) for row in self._owned_rows(
            "category_budgets", user_id, [self._query_equal("month", month)])]

    def op_set_category_budget(self, user_id, p):
        month, category = _valid_month(p.get("month")), str(p.get("category", ""))
        if category not in CATEGORIES:
            raise RequestProblem(400, "Choose a valid expense category.")
        amount = _amount_paise(p.get("amount"), allow_zero=True)
        rows = self._owned_rows("category_budgets", user_id,
            [self._query_equal("month", month), self._query_equal("category", category)])
        values = {"month": month, "category": category, "amount_paise": amount}
        if rows:
            self._update("category_budgets", user_id, rows[0]["$id"], values)
        else:
            self._create("category_budgets", user_id, values)
        return True

    def op_create_recurring_rule(self, user_id, p):
        start, end = _valid_date(p.get("start_date")), _valid_date(p.get("end_date"), optional=True)
        cadence, category = p.get("cadence"), str(p.get("category", ""))
        if cadence not in ("weekly", "monthly") or category not in CATEGORIES:
            raise RequestProblem(400, "Choose a valid category and recurrence schedule.")
        if end and end < start:
            raise RequestProblem(400, "The end date must be on or after the start date.")
        row = self._create("recurring_rules", user_id, {
            "start_date": start, "next_due": start, "end_date": end,
            "amount_paise": _amount_paise(p.get("amount")), "category": category,
            "description": str(p.get("description") or "").strip(), "cadence": cadence, "active": True,
        })
        return row.get("$id")

    def op_list_recurring_rules(self, user_id, p):
        return [_public_row(row) for row in self._owned_rows("recurring_rules", user_id)]

    def op_set_recurring_active(self, user_id, p):
        row = self._owned_row("recurring_rules", user_id, str(p.get("id", "")))
        self._update("recurring_rules", user_id, row["$id"], {"active": bool(p.get("active"))})
        return True

    def op_generate_due_transactions(self, user_id, p):
        through = _valid_date(p.get("through_date"))
        created = 0
        rules = self._owned_rows("recurring_rules", user_id, [self._query_equal("active", True)])
        for rule in rules:
            due = rule["next_due"]
            while due <= through and (not rule.get("end_date") or due <= rule["end_date"]):
                row = self._create("expenses", user_id, {
                    "date": due, "amount_paise": int(rule["amount_paise"]),
                    "category": rule["category"], "description": rule.get("description", ""),
                    "kind": "expense", "recurrence_id": rule["$id"],
                }, duplicate_ok=True)
                if row is not None:
                    created += 1
                due = _next_occurrence(due, rule["cadence"])
            self._update("recurring_rules", user_id, rule["$id"], {
                "next_due": due, "active": not (rule.get("end_date") and due > rule["end_date"]),
            })
        return created

    def op_create_savings_goal(self, user_id, p):
        name = str(p.get("name", "")).strip()
        if not name:
            raise RequestProblem(400, "Give your savings goal a name.")
        row = self._create("savings_goals", user_id, {
            "name": name, "target_paise": _amount_paise(p.get("target")),
            "saved_paise": _amount_paise(p.get("saved", "0"), allow_zero=True),
            "target_date": _valid_date(p.get("target_date"), optional=True),
        })
        return row.get("$id")

    def op_list_savings_goals(self, user_id, p):
        return [_public_row(row) for row in self._owned_rows("savings_goals", user_id)]

    def op_update_savings_goal(self, user_id, p):
        name = str(p.get("name", "")).strip()
        if not name:
            raise RequestProblem(400, "Give your savings goal a name.")
        self._update("savings_goals", user_id, str(p.get("id", "")), {
            "name": name, "target_paise": _amount_paise(p.get("target")),
            "saved_paise": _amount_paise(p.get("saved"), allow_zero=True),
            "target_date": _valid_date(p.get("target_date"), optional=True),
        })
        return True

    def op_delete_savings_goal(self, user_id, p):
        return self._delete("savings_goals", user_id, str(p.get("id", "")))


def _transaction_values(params):
    kind = params.get("kind", "expense")
    category = str(params.get("category", "")).strip()
    if kind not in ("expense", "income"):
        raise RequestProblem(400, "Choose income or expense.")
    if kind == "expense" and category not in CATEGORIES:
        raise RequestProblem(400, "Choose a valid expense category.")
    if not category:
        raise RequestProblem(400, "Enter a category.")
    description = str(params.get("description") or "").strip()
    if len(description) > 500:
        raise RequestProblem(400, "Description is too long.")
    return {"date": _valid_date(params.get("date")), "amount_paise": _amount_paise(params.get("amount")),
            "category": category, "description": description, "kind": kind}


def _public_row(row):
    result = {key: value for key, value in row.items() if not key.startswith("$")}
    result["id"] = row.get("$id", "")
    return result


def main(context):
    req = context.req
    headers = req.headers
    user_jwt = headers.get("x-appwrite-user-jwt")
    claimed_user_id = headers.get("x-appwrite-user-id")
    project_id = os.getenv("APPWRITE_FUNCTION_PROJECT_ID", "")
    endpoint = os.getenv("APPWRITE_FUNCTION_API_ENDPOINT", "")
    database_id = os.getenv("PAISAFLOW_DATABASE_ID", "")
    api_key = headers.get("x-appwrite-key", "")
    if not all((user_jwt, claimed_user_id, project_id, endpoint, database_id, api_key)):
        return context.res.json({"ok": False, "error": "Authentication required."}, 401)
    try:
        identity = requests.get(f"{endpoint.rstrip('/')}/account",
            headers={"X-Appwrite-Project": project_id, "X-Appwrite-JWT": user_jwt}, timeout=10)
        if identity.status_code != 200 or identity.json().get("$id") != claimed_user_id:
            return context.res.json({"ok": False, "error": "Authentication required."}, 401)
        request_data = req.body_json
        if isinstance(request_data, str):
            request_data = json.loads(request_data)
        operation = request_data.get("operation") if isinstance(request_data, dict) else None
        params = request_data.get("params", {}) if isinstance(request_data, dict) else None
        api = FinanceAPI(endpoint, project_id, database_id, api_key)
        result = api.dispatch(claimed_user_id, operation, params)
        return context.res.json({"ok": True, "data": result}, 200)
    except RequestProblem as error:
        return context.res.json({"ok": False, "error": error.message}, error.status)
    except (ValueError, TypeError, json.JSONDecodeError):
        return context.res.json({"ok": False, "error": "Invalid request."}, 400)
    except Exception:
        # Do not log request bodies, financial values, JWTs, session cookies, or SDK errors.
        return context.res.json({"ok": False, "error": "The finance service could not complete that request."}, 503)
