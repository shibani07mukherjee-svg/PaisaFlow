"""Supabase data access. Every call also filters by the verified current user."""

from .logic import CATEGORIES, next_occurrence, to_paise, validate_date, validate_month


class UserStore:
    def __init__(self, client, user_id):
        self.client = client
        self.user_id = str(user_id)

    def _owned(self, table):
        return self.client.table(table).select("*").eq("user_id", self.user_id)

    def get_profile(self):
        rows = self.client.table("profiles").select("id,display_name,created_at").eq(
            "id", self.user_id).limit(1).execute().data or []
        return rows[0] if rows else {"id": self.user_id, "display_name": ""}

    def update_profile(self, display_name):
        self.client.table("profiles").update({"display_name": str(display_name).strip()}).eq(
            "id", self.user_id).execute()

    def list_expenses(self, month=None):
        query = self._owned("expenses")
        if month:
            month = validate_month(month)
            query = query.gte("date", f"{month}-01").lt("date", _next_month(month))
        return query.order("date", desc=True).execute().data or []

    def get_expense(self, expense_id):
        result = self._owned("expenses").eq("id", str(expense_id)).limit(1).execute().data or []
        return result[0] if result else None

    def add_transaction(self, expense_date, amount, category, description="", kind="expense", recurrence_id=None):
        payload = self._transaction_values(expense_date, amount, category, description, kind)
        payload.update(user_id=self.user_id, recurrence_id=recurrence_id)
        result = self.client.table("expenses").insert(payload).execute()
        return result.data[0]["id"]

    def update_transaction(self, transaction_id, expense_date, amount, category, description, kind):
        payload = self._transaction_values(expense_date, amount, category, description, kind)
        result = self.client.table("expenses").update(payload).eq("user_id", self.user_id).eq("id", str(transaction_id)).execute()
        if not result.data:
            raise ValueError("That transaction could not be found.")

    def delete_expense(self, transaction_id):
        self.client.table("expenses").delete().eq("user_id", self.user_id).eq("id", str(transaction_id)).execute()

    @staticmethod
    def _transaction_values(expense_date, amount, category, description, kind):
        valid_date = validate_date(expense_date)
        amount_paise = to_paise(amount)
        if kind not in ("expense", "income"):
            raise ValueError("Choose income or expense.")
        if kind == "expense" and category not in CATEGORIES:
            raise ValueError("Choose a category from the provided list.")
        return {"date": valid_date, "amount_paise": amount_paise,
                "category": str(category).strip(), "description": str(description or "").strip(), "kind": kind}

    def get_budget(self, month):
        month = validate_month(month)
        rows = self._owned("monthly_budgets").eq("month", month).limit(1).execute().data or []
        return int(rows[0]["amount_paise"]) if rows else None

    def set_budget(self, month, amount):
        month = validate_month(month)
        self.client.table("monthly_budgets").upsert(
            {"user_id": self.user_id, "month": month, "amount_paise": to_paise(amount, allow_zero=True)},
            on_conflict="user_id,month").execute()

    def list_category_budgets(self, month):
        month = validate_month(month)
        return self._owned("category_budgets").eq("month", month).order("category").execute().data or []

    def set_category_budget(self, month, category, amount):
        month = validate_month(month)
        if category not in CATEGORIES:
            raise ValueError("Choose a category from the provided list.")
        self.client.table("category_budgets").upsert(
            {"user_id": self.user_id, "month": month, "category": category,
             "amount_paise": to_paise(amount, allow_zero=True)},
            on_conflict="user_id,month,category").execute()

    def create_recurring_rule(self, start_date, amount, category, description, cadence, end_date=None):
        start_date = validate_date(start_date)
        end_date = validate_date(end_date) if end_date else None
        if end_date and end_date < start_date:
            raise ValueError("End date must be on or after start date.")
        if category not in CATEGORIES or cadence not in ("weekly", "monthly"):
            raise ValueError("Choose a valid category and weekly or monthly schedule.")
        result = self.client.table("recurring_rules").insert({
            "user_id": self.user_id, "start_date": start_date, "next_due": start_date,
            "end_date": end_date, "amount_paise": to_paise(amount), "category": category,
            "description": str(description or "").strip(), "cadence": cadence,
        }).execute()
        return result.data[0]["id"]

    def list_recurring_rules(self):
        return self._owned("recurring_rules").order("id", desc=True).execute().data or []

    def set_recurring_active(self, rule_id, active):
        self.client.table("recurring_rules").update({"active": bool(active)}).eq("user_id", self.user_id).eq("id", str(rule_id)).execute()

    def generate_due_transactions(self, through_date):
        through_date = validate_date(through_date)
        created = 0
        for rule in self._owned("recurring_rules").eq("active", True).execute().data or []:
            due = rule["next_due"]
            while due <= through_date and (not rule["end_date"] or due <= rule["end_date"]):
                # The owner-scoped unique constraint makes this safe to retry.
                existing = self.client.table("expenses").select("id").eq("user_id", self.user_id).eq(
                    "recurrence_id", rule["id"]).eq("date", due).limit(1).execute().data or []
                if not existing:
                    try:
                        self.client.table("expenses").insert({
                            "user_id": self.user_id, "date": due, "amount_paise": rule["amount_paise"],
                            "category": rule["category"], "description": rule["description"],
                            "kind": "expense", "recurrence_id": rule["id"],
                        }).execute()
                        created += 1
                    except Exception:
                        # Two tabs may generate the same occurrence together. The
                        # unique owner/rule/date index makes one insert lose safely.
                        raced = self.client.table("expenses").select("id").eq("user_id", self.user_id).eq(
                            "recurrence_id", rule["id"]).eq("date", due).limit(1).execute().data or []
                        if not raced:
                            raise
                due = next_occurrence(due, rule["cadence"])
            self.client.table("recurring_rules").update({
                "next_due": due, "active": not (rule["end_date"] and due > rule["end_date"]),
            }).eq("user_id", self.user_id).eq("id", rule["id"]).execute()
        return created

    def create_savings_goal(self, name, target, saved="0", target_date=None):
        name = str(name).strip()
        if not name:
            raise ValueError("Give your savings goal a name.")
        valid_date = validate_date(target_date) if target_date else None
        result = self.client.table("savings_goals").insert({
            "user_id": self.user_id, "name": name, "target_paise": to_paise(target),
            "saved_paise": to_paise(saved, allow_zero=True), "target_date": valid_date,
        }).execute()
        return result.data[0]["id"]

    def list_savings_goals(self):
        return self._owned("savings_goals").order("id", desc=True).execute().data or []

    def update_savings_goal(self, goal_id, name, target, saved, target_date=None):
        name = str(name).strip()
        if not name:
            raise ValueError("Give your savings goal a name.")
        valid_date = validate_date(target_date) if target_date else None
        result = self.client.table("savings_goals").update({
            "name": name, "target_paise": to_paise(target), "saved_paise": to_paise(saved, allow_zero=True),
            "target_date": valid_date,
        }).eq("user_id", self.user_id).eq("id", str(goal_id)).execute()
        if not result.data:
            raise ValueError("That savings goal could not be found.")

    def delete_savings_goal(self, goal_id):
        self.client.table("savings_goals").delete().eq("user_id", self.user_id).eq("id", str(goal_id)).execute()


def _next_month(month):
    year, number = map(int, month.split("-"))
    return f"{year + (number == 12):04d}-{1 if number == 12 else number + 1:02d}-01"
