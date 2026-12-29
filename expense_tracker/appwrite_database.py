"""Finance-store client that sends every operation through the trusted Function."""

import json
import os

import requests

from .appwrite_auth import AppwriteConfigurationError


class AppwriteFunctionStore:
    """No direct TablesDB calls are made by PaisaFlow's Streamlit process."""

    def __init__(self, auth, database_id=None, function_id=None, http=None):
        self.auth = auth
        self.database_id = database_id or os.getenv("APPWRITE_DATABASE_ID") or _streamlit_secret("APPWRITE_DATABASE_ID", "database_id")
        self.function_id = function_id or os.getenv("APPWRITE_FUNCTION_ID") or _streamlit_secret("APPWRITE_FUNCTION_ID", "function_id")
        if not self.database_id or not self.function_id:
            raise AppwriteConfigurationError("Configure APPWRITE_DATABASE_ID and APPWRITE_FUNCTION_ID for finance access.")
        self.http = http or requests.Session()

    def _call(self, operation, **params):
        if not self.auth.session_secret:
            raise AppwriteConfigurationError("Sign in again to continue.")
        response = self.http.post(
            f"{self.auth.endpoint}/functions/{self.function_id}/executions",
            headers={"X-Appwrite-Project": self.auth.project_id},
            cookies={self.auth._session_cookie_name: self.auth.session_secret},
            json={"body": json.dumps({"operation": operation, "params": params}),
                  "async": False, "path": "/", "method": "POST"},
            timeout=35,
        )
        if not 200 <= response.status_code < 300:
            raise RuntimeError("The finance service could not complete that request.")
        try:
            execution = response.json()
            status = int(execution.get("responseStatusCode", 500))
            body = json.loads(execution.get("responseBody") or "{}")
        except (ValueError, TypeError, AttributeError):
            raise RuntimeError("The finance service returned an unreadable response.") from None
        if not 200 <= status < 300:
            if status == 404:
                raise ValueError("That record could not be found.")
            if status == 400:
                raise ValueError(body.get("error", "Check the submitted values."))
            raise RuntimeError("The finance service could not complete that request.")
        if not isinstance(body, dict) or body.get("ok") is not True:
            raise RuntimeError("The finance service returned an invalid response.")
        return body.get("data")

    def list_expenses(self, month=None):
        return self._call("list_expenses", month=month) or []

    def add_transaction(self, expense_date, amount, category, description="", kind="expense", recurrence_id=None):
        return self._call("add_transaction", date=expense_date, amount=amount, category=category,
                          description=description, kind=kind, recurrence_id=recurrence_id)

    def update_transaction(self, transaction_id, expense_date, amount, category, description, kind):
        return self._call("update_transaction", id=str(transaction_id), date=expense_date,
                          amount=amount, category=category, description=description, kind=kind)

    def delete_expense(self, transaction_id):
        return self._call("delete_expense", id=str(transaction_id))

    def get_budget(self, month):
        return self._call("get_budget", month=month)

    def set_budget(self, month, amount):
        return self._call("set_budget", month=month, amount=amount)

    def list_category_budgets(self, month):
        return self._call("list_category_budgets", month=month) or []

    def set_category_budget(self, month, category, amount):
        return self._call("set_category_budget", month=month, category=category, amount=amount)

    def create_recurring_rule(self, start_date, amount, category, description, cadence, end_date=None):
        return self._call("create_recurring_rule", start_date=start_date, amount=amount,
                          category=category, description=description, cadence=cadence, end_date=end_date)

    def list_recurring_rules(self):
        return self._call("list_recurring_rules") or []

    def set_recurring_active(self, rule_id, active):
        return self._call("set_recurring_active", id=str(rule_id), active=bool(active))

    def generate_due_transactions(self, through_date):
        return self._call("generate_due_transactions", through_date=through_date)

    def create_savings_goal(self, name, target, saved="0", target_date=None):
        return self._call("create_savings_goal", name=name, target=target, saved=saved,
                          target_date=target_date)

    def list_savings_goals(self):
        return self._call("list_savings_goals") or []

    def update_savings_goal(self, goal_id, name, target, saved, target_date=None):
        return self._call("update_savings_goal", id=str(goal_id), name=name, target=target,
                          saved=saved, target_date=target_date)

    def delete_savings_goal(self, goal_id):
        return self._call("delete_savings_goal", id=str(goal_id))


def _streamlit_secret(top_level_key, nested_key):
    try:
        import streamlit as st
        return st.secrets.get(top_level_key) or st.secrets.get("appwrite", {}).get(nested_key)
    except Exception:
        return None
