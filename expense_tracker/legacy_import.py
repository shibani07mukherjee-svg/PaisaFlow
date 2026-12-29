"""Copy this app's old SQLite records to one signed-in account, without deleting them."""

import sqlite3
from pathlib import Path


def _rows(connection, table):
    try:
        return [dict(row) for row in connection.execute(f'SELECT * FROM "{table}"')]
    except sqlite3.OperationalError:
        return []


def import_sqlite_records(client, user_id, sqlite_path):
    """Import missing legacy rows only. Re-running will not overwrite cloud edits."""
    path = Path(sqlite_path).resolve()
    if not path.is_file():
        raise FileNotFoundError("The local SQLite database file was not found.")
    source = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    source.row_factory = sqlite3.Row
    report = {"expenses": 0, "monthly_budgets": 0, "category_budgets": 0,
              "recurring_rules": 0, "savings_goals": 0}
    try:
        # Import rules first so generated transactions can point at their matching
        # cloud rule. Legacy IDs make interrupted imports safe to resume.
        rule_ids = {}
        for row in _rows(source, "recurring_rules"):
            legacy_id = str(row["id"])
            found = (client.table("recurring_rules").select("id").eq("user_id", user_id)
                     .eq("legacy_id", legacy_id).limit(1).execute().data or [])
            if found:
                rule_ids[row["id"]] = found[0]["id"]
                continue
            payload = {key: row.get(key) for key in (
                "start_date", "next_due", "end_date", "amount_paise", "category", "description", "cadence", "active")}
            payload.update(user_id=user_id, legacy_id=legacy_id)
            result = client.table("recurring_rules").insert(payload).execute()
            rule_ids[row["id"]] = result.data[0]["id"]
            report["recurring_rules"] += 1

        for row in _rows(source, "expenses"):
            legacy_id = str(row["id"])
            found = (client.table("expenses").select("id").eq("user_id", user_id)
                     .eq("legacy_id", legacy_id).limit(1).execute().data or [])
            if found:
                continue
            recurrence_id = rule_ids.get(row.get("recurrence_id"))
            payload = {key: row.get(key) for key in ("date", "amount_paise", "category", "description")}
            payload.update(user_id=user_id, legacy_id=legacy_id,
                           kind=row.get("kind", "expense"), recurrence_id=recurrence_id)
            client.table("expenses").insert(payload).execute()
            report["expenses"] += 1

        for row in _rows(source, "monthly_budgets"):
            found = (client.table("monthly_budgets").select("month").eq("user_id", user_id)
                     .eq("month", row["month"]).limit(1).execute().data or [])
            if not found:
                client.table("monthly_budgets").insert({
                    "user_id": user_id, "month": row["month"], "amount_paise": row["amount_paise"]}).execute()
                report["monthly_budgets"] += 1

        for row in _rows(source, "category_budgets"):
            found = (client.table("category_budgets").select("category").eq("user_id", user_id)
                     .eq("month", row["month"]).eq("category", row["category"]).limit(1).execute().data or [])
            if not found:
                client.table("category_budgets").insert({
                    "user_id": user_id, "month": row["month"], "category": row["category"],
                    "amount_paise": row["amount_paise"]}).execute()
                report["category_budgets"] += 1

        for row in _rows(source, "savings_goals"):
            legacy_id = str(row["id"])
            found = (client.table("savings_goals").select("id").eq("user_id", user_id)
                     .eq("legacy_id", legacy_id).limit(1).execute().data or [])
            if found:
                continue
            payload = {key: row.get(key) for key in ("name", "target_paise", "saved_paise", "target_date")}
            payload.update(user_id=user_id, legacy_id=legacy_id)
            client.table("savings_goals").insert(payload).execute()
            report["savings_goals"] += 1
    finally:
        source.close()
    return report
