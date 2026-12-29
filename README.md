# PaisaFlow

### Smart Money. Better Flow.

PaisaFlow is a personal finance tracker built as a no-login portfolio demo. Explore a dashboard, record transactions, manage budgets, track recurring expenses, and work toward savings goals.

## Live demo

**Streamlit Community Cloud:** _Coming soon — the live demo link will be added here._

## Screenshots

_Screenshots coming soon._

<!-- Add dashboard, transactions, and budget screenshots here when available. -->

## Features

- **Welcome:** choose fictional sample data or start with an empty demo.
- **Dashboard:** review income, spending, budget progress, and visual trends.
- **Transactions:** add income or expenses, filter and search records, edit or delete entries, and export filtered transactions as CSV.
- **Budgets:** set a monthly spending limit and category budgets.
- **Recurring expenses:** schedule weekly or monthly expenses and process items when they are due.
- **Savings goals:** create goals and track progress toward each target.
- **Session-only demos:** try the app without creating an account; each visitor’s changes stay isolated and reset when the demo session ends.

## Tech stack

- Python
- Streamlit
- SQLite in-memory databases for public demo sessions
- Pandas and Plotly for data handling and charts
- Pytest for automated tests

## Run locally

Requirements: Python 3.10 or newer.

Clone the repository and enter the project folder:

```bash
git clone https://github.com/shibani07mukherjee-svg/PaisaFlow.git
cd PaisaFlow
```

Create and activate a virtual environment, then install dependencies.

**Windows PowerShell**

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

**macOS or Linux**

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Start PaisaFlow:

```bash
python -m streamlit run app.py
```

No account, API key, or cloud configuration is required for the public demo.

## Demo privacy

- The **Sample Data** option uses fictional example finance records defined in the app’s source code.
- **Empty Demo** starts without transactions, budgets, recurring expenses, or savings goals.
- Each visitor gets a separate in-memory database. Changes are temporary to that Streamlit session and reset when it ends.
- The public demo does not read or write `expenses.db` or other local database files.
- Please do not enter real financial information in the demo.

## GitHub project

Repository: [shibani07mukherjee-svg/PaisaFlow](https://github.com/shibani07mukherjee-svg/PaisaFlow)

The Streamlit app entry point is `app.py`. Project dependencies are listed in `requirements.txt`.

## Optional integrations

The repository includes code and setup references for Supabase and Appwrite integrations. They are optional, are not required for the public demo, and have not been provisioned or deployed. The public demo runs without their credentials.

## Tests

Run the test suite with:

```bash
python -m pytest -q
```
