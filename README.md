# PaisaFlow — Smart Money. Better Flow.

A personal finance app built with Streamlit and SQLite, with an optional Supabase Auth/Postgres account flow. PaisaFlow keeps the existing dark neon purple design and supports the dashboard, transactions, budgets, recurring expenses, and savings goals. Amounts remain stored in integer paise.

## Public no-login demo

With no cloud provider configured, PaisaFlow opens in public demo mode. Visitors start on a welcome page and choose **Explore with Sample Data** or **Start with an Empty Demo**, then can use the dashboard, transactions, budgets, recurring expenses, and savings goals without creating an account.

Sample data consists of fictional example transactions, a budget, a recurring expense, and a savings goal defined in `expense_tracker/demo_store.py`. Each visitor gets an isolated in-memory SQLite session. Empty Demo starts with the same schema but no finance records. Edits disappear when the session ends, and choosing either option again starts that mode fresh. No SQLite database file is needed for the public demo, and it does not open or write to `expenses.db`.

Do not enter real financial information in the public demo. If you run this project in authenticated Supabase or Appwrite mode, the existing account flow and its account-scoped storage remain available.

## Preview locally

Run the public demo without Supabase or Appwrite credentials. From the project folder, install the listed requirements if needed and launch:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

When Supabase and Appwrite settings are absent, this command starts the public demo described above. `expenses.db` is reserved for the existing local data and import workflow; public demo interactions use temporary in-memory databases.

## Optional Supabase account mode

Use Python 3.10 or newer. Create a Supabase project in your own account, then copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml` and fill in the project URL and **publishable** key. You can use the environment variable names in `.env.example` instead. Do not put a secret/service-role key in the app configuration.

Apply `supabase/migrations/20261219010100_user_accounts_and_rls.sql` to the Supabase project using its SQL editor or the Supabase CLI. This creates the profile and finance tables and enables owner-only RLS policies. Until this migration has been applied, the app cannot access the financial tables.

Then install and launch:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Supabase Auth handles password storage and email confirmation. The app holds the signed-in session in that browser session's Streamlit state. It never stores passwords in SQLite or in a public profile/finance table. Do not log or share session tokens. The Supabase implementation and migration are retained as-is; local preview does not apply or alter them.

## Legacy local record import

The migration helper in `expense_tracker/legacy_import.py` can copy an existing SQLite database into an authenticated Supabase account. It is not exposed in the current app navigation. It reads the source database read-only and does not delete or modify it. Keep private finance databases out of the repository and retain a separate backup before any migration.

## Security model

- Supabase Auth verifies passwords; password values are sent only to its authentication endpoint.
- Each app request uses the current signed-in user's Supabase session.
- App queries include the current user ID, and PostgreSQL RLS independently checks `auth.uid() = user_id` on every user-owned table.
- The schema grants no access to signed-out `anon` requests. The app uses only the publishable key. Never put a Supabase secret/service-role key in this app; those keys can bypass RLS.
- A profile's ID comes from the Auth account, not from a user-editable field. RLS prevents changing ownership IDs.

## Tests

Run Python tests:

```powershell
python -m pytest -q
```

They cover registration checks, safe session cleanup, ownership filters on database requests, and the existing expense/budget calculations. For live PostgreSQL RLS tests, start a local Supabase stack and run:

```powershell
supabase start
supabase test db
```

The pgTAP suite in `supabase/tests/` checks that one signed-in user cannot view another user's finance rows or create/update records under another ID. No Supabase project is created, configured, or deployed by this repository.

## Appwrite account mode (implementation staged, not deployed)

When Appwrite settings are configured, Appwrite is selected ahead of Supabase. Add `APPWRITE_ENDPOINT`, `APPWRITE_PROJECT_ID`, `APPWRITE_DATABASE_ID`, and `APPWRITE_FUNCTION_ID` to `.env` or the `[appwrite]` section of `.streamlit/secrets.toml`. The example values are placeholders. Do not put an Appwrite API key in these settings.

Registration, login, logout, and display-name updates use the Appwrite Account API. The session secret stays in Streamlit's server-side session state. Finance operations go through the authenticated `paisaflow-finance-api` Appwrite Function. That Function verifies the caller, derives the owner ID itself, rejects user-supplied owner/permission fields, and performs owner-scoped, paginated row operations. Its short-lived Appwrite Function key must be scoped only to row reads and writes and must never be exposed to the app user.

The Function source is in `appwrite/functions/paisaflow_finance_api/`. The table and permission proposal is in `appwrite/schema-review.json`, `appwrite/permissions-review.json`, and `appwrite/README-review.md`. **No Appwrite schema has been applied and the Function has not been deployed.** Appwrite mode cannot access finance records until the schema and Function are separately approved, configured, and deployed. Local SQLite preview remains available when cloud settings are absent; the existing SQLite file and Supabase files are unchanged.

## Local data and privacy

Keep `expenses.db` and any personal finance database private. `.gitignore` excludes all SQLite database files, environment files, secrets, and cache artifacts. The public demo's fictional examples are defined in source code and seeded only into each visitor's in-memory session.
