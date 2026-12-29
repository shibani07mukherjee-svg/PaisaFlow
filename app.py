"""Multi-user Streamlit finance tracker; Postgres RLS is the data boundary."""

from datetime import date, timedelta
import sqlite3

import pandas as pd
import plotly.express as px
import streamlit as st

from expense_tracker import auth_service
from expense_tracker.appwrite_auth import AppwriteAuth, AppwriteConfigurationError
from expense_tracker.appwrite_database import AppwriteFunctionStore
from expense_tracker.demo_store import DemoStore
from expense_tracker.logic import CATEGORIES, budget_status, filter_transactions, goal_progress, sum_paise
from expense_tracker.supabase_database import UserStore


THEMES = {
    "dark": {
        "background": "radial-gradient(ellipse at 80% 0%, #20112f 0, #100d17 42%, #080710 100%)",
        "sidebar": "#100d17",
        "surface": "#17121f",
        "text": "#f5efff",
        "muted": "#b8a9cc",
        "border": "#39234f",
        "purple": "#bb86fc",
        "pink": "#f472b6",
        "blue": "#38bdf8",
        "grid": "#30233f",
        "chart_colors": ["#bb86fc", "#f472b6", "#38bdf8", "#9b5de5", "#e0aaff"],
    },
    "light": {
        "background": "radial-gradient(ellipse at 80% 0%, #e8dcff 0, #f8f5ff 42%, #ffffff 100%)",
        "sidebar": "#f5f0ff",
        "surface": "#ffffff",
        "text": "#271a38",
        "muted": "#6d5d7d",
        "border": "#dfd2ef",
        "purple": "#7836d8",
        "pink": "#d946a1",
        "blue": "#1477c9",
        "grid": "#e7def0",
        "chart_colors": ["#7836d8", "#d946a1", "#1477c9", "#9b5de5", "#c02685"],
    },
}


def rupees(paise):
    return f"₹{paise / 100:,.2f}"


def chart_theme(fig, theme_mode):
    palette = THEMES[theme_mode]
    fig.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      font_color=palette["text"], colorway=palette["chart_colors"],
                      margin={"l": 12, "r": 12, "t": 52, "b": 12}, autosize=True)
    fig.update_xaxes(gridcolor=palette["grid"], zerolinecolor=palette["border"])
    fig.update_yaxes(gridcolor=palette["grid"], zerolinecolor=palette["border"])
    return fig


def open_dashboard():
    st.session_state["page_navigation"] = "Dashboard"


def choose_demo(mode):
    previous_store = st.session_state.pop("demo_store", None)
    if previous_store:
        previous_store.close()
    st.session_state["demo_choice"] = mode
    st.session_state["page_navigation"] = "Dashboard"


st.set_page_config(page_title="PaisaFlow — Smart Money. Better Flow.", page_icon="₹", layout="wide", initial_sidebar_state="auto")
theme_mode = "light" if st.session_state.get("light_theme", False) else "dark"
palette = THEMES[theme_mode]
css_variables = "\n".join(
    f"--pf-{name.replace('_', '-')}: {value};"
    for name, value in palette.items()
    if name != "chart_colors"
)
st.markdown(f"""
<style>
:root {{ color-scheme: {theme_mode}; {css_variables} }}
.stApp {{ background: var(--pf-background); color: var(--pf-text); }}
[data-testid="stHeader"] {{ background: transparent; }}
[data-testid="stSidebar"] {{ background: var(--pf-sidebar); border-right: 1px solid var(--pf-border); }}
.block-container {{ width: 100%; max-width: 1440px; padding: 1.6rem 2.25rem 3rem; overflow-x: clip; }}
h1, h2, h3, p, label {{ color: var(--pf-text); overflow-wrap: anywhere; }}
[data-testid="stCaptionContainer"] {{ color: var(--pf-muted); }}
[data-testid="stMetric"] {{ min-width: 0; background: var(--pf-surface); border: 1px solid var(--pf-border); border-radius: 14px; padding: 16px; overflow-wrap: anywhere; }}
[data-testid="stMetricLabel"] {{ color: var(--pf-muted); }}
[data-testid="stMetricValue"] {{ color: var(--pf-purple); font-variant-numeric: tabular-nums; }}
div.stButton > button, div.stFormSubmitButton > button, div.stDownloadButton > button {{ min-height: 44px; border: 1px solid var(--pf-border); border-radius: 11px; color: var(--pf-text); background: var(--pf-surface); font-weight: 600; transition: border-color .15s ease, box-shadow .15s ease, transform .15s ease; }}
div.stButton > button:hover, div.stFormSubmitButton > button:hover, div.stDownloadButton > button:hover {{ border-color: var(--pf-blue); box-shadow: 0 0 0 2px color-mix(in srgb, var(--pf-blue) 22%, transparent); }}
button[kind="primary"] {{ color: #fff; background: linear-gradient(115deg, var(--pf-purple), var(--pf-pink)); border-color: var(--pf-purple); box-shadow: 0 4px 18px color-mix(in srgb, var(--pf-purple) 24%, transparent); }}
button[kind="primary"]:hover {{ color: #fff; border-color: var(--pf-blue); filter: brightness(1.06); }}
div[data-baseweb="input"] > div, div[data-baseweb="select"] > div, div[data-baseweb="textarea"] > div {{ min-height: 44px; background: var(--pf-surface); border-color: var(--pf-border); color: var(--pf-text); }}
div[data-baseweb="popover"], ul[data-baseweb="menu"] {{ background: var(--pf-surface); border-color: var(--pf-border); }}
li[role="option"] {{ color: var(--pf-text); }}
li[role="option"]:hover {{ background: color-mix(in srgb, var(--pf-purple) 14%, var(--pf-surface)); }}
input, textarea {{ color: var(--pf-text) !important; }}
input:focus, textarea:focus {{ border-color: var(--pf-blue) !important; box-shadow: 0 0 0 1px var(--pf-blue) !important; }}
section[data-testid="stSidebar"] div[role="radiogroup"] label {{ min-height: 44px; padding: 8px 12px; border-radius: 10px; }}
section[data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked) {{ background: color-mix(in srgb, var(--pf-purple) 15%, var(--pf-sidebar)); border-left: 3px solid var(--pf-pink); }}
input[type="checkbox"], input[type="radio"] {{ accent-color: var(--pf-purple); }}
[data-testid="stAlert"] {{ background: var(--pf-surface); border: 1px solid var(--pf-border); border-left: 4px solid var(--pf-blue); border-radius: 12px; color: var(--pf-text); }}
[data-testid="stProgress"] [role="progressbar"] > div {{ background: linear-gradient(90deg, var(--pf-purple), var(--pf-blue)); }}
[data-testid="stExpander"] {{ border-color: var(--pf-border); border-radius: 12px; }}
[data-testid="stDataFrame"] {{ width: 100%; max-width: 100%; overflow-x: auto; border: 1px solid var(--pf-border); border-radius: 12px; }}
[data-testid="stPlotlyChart"] {{ width: 100%; max-width: 100%; min-width: 0; overflow: hidden; }}
[data-testid="stPlotlyChart"] .js-plotly-plot, [data-testid="stPlotlyChart"] .plot-container {{ max-width: 100%; }}
.auth-card {{ width: min(100%, 520px); margin: 4vh auto; padding: 1.5rem; border: 1px solid var(--pf-purple); border-radius: 18px; background: var(--pf-surface); box-shadow: 0 0 32px color-mix(in srgb, var(--pf-purple) 14%, transparent); }}
@media (max-width: 768px) {{
  .block-container {{ padding: 1rem .9rem 2rem; }}
  div[data-testid="stHorizontalBlock"] {{ flex-wrap: wrap !important; gap: .75rem !important; }}
  div[data-testid="stHorizontalBlock"] > div[data-testid="column"] {{ flex: 1 1 calc(50% - .75rem) !important; width: calc(50% - .75rem) !important; min-width: 0 !important; }}
  [data-testid="stMetric"] {{ padding: 12px; }}
  [data-testid="stMetricValue"] {{ font-size: clamp(1.15rem, 5vw, 1.65rem); }}
  h1 {{ font-size: 1.85rem !important; line-height: 1.15 !important; }}
  h2 {{ font-size: 1.45rem !important; }}
  div[data-testid="stPlotlyChart"] {{ margin-inline: 0; }}
  div[data-testid="stDataFrame"] {{ overflow-x: auto; }}
  div.stButton > button, div.stFormSubmitButton > button, div.stDownloadButton > button {{ width: 100%; min-height: 46px; }}
  .auth-card {{ padding: 1.1rem; }}
}}
@media (max-width: 480px) {{
  .block-container {{ padding: .85rem .75rem 1.5rem; }}
  div[data-testid="stHorizontalBlock"] > div[data-testid="column"] {{ flex-basis: 100% !important; width: 100% !important; }}
  h1 {{ font-size: 1.7rem !important; }}
  input, textarea, select {{ font-size: 16px !important; }}
}}
</style>
""", unsafe_allow_html=True)

st.title("PaisaFlow")
st.caption("Smart Money. Better Flow.")
st.sidebar.toggle("Light theme", key="light_theme")

local_mode = False
appwrite_mode = False
appwrite_auth = None
try:
    appwrite_auth = AppwriteAuth(session_secret=st.session_state.get("appwrite_session_secret"))
    appwrite_mode = True
except AppwriteConfigurationError:
    pass

client = None
if not appwrite_mode:
    try:
        client = auth_service.create_supabase_client(
            st.session_state.get("access_token"), st.session_state.get("refresh_token"))
    except auth_service.AuthConfigurationError:
        local_mode = True
    except Exception:
        # Do not echo SDK errors, request headers, or tokens into the UI.
        auth_service.clear_session(st.session_state)
        try:
            client = auth_service.create_supabase_client()
        except auth_service.AuthConfigurationError:
            local_mode = True
            client = None

authenticated_user = {"id": "local", "email": "Local SQLite", "display_name": "Local preview"} if local_mode else None
if appwrite_mode and st.session_state.get("appwrite_session_secret"):
    try:
        authenticated_user = appwrite_auth.get_account()
    except Exception:
        st.session_state.pop("appwrite_session_secret", None)
        st.session_state.pop("authenticated_user", None)
        appwrite_auth = AppwriteAuth()
if not appwrite_mode and not local_mode and st.session_state.get("access_token"):
    try:
        response = client.auth.get_user()
        authenticated_user = auth_service.user_dict(response)
        session = client.auth.get_session()
        if session:
            auth_service.save_session(st.session_state, session)
        if authenticated_user:
            st.session_state["authenticated_user"] = authenticated_user
    except Exception:
        auth_service.clear_session(st.session_state)
        client = auth_service.create_supabase_client()

if not local_mode and not authenticated_user:
    st.markdown('<div class="auth-card">', unsafe_allow_html=True)
    st.subheader("Welcome")
    st.caption("Sign in to keep your personal finance data private to your account.")
    login_tab, register_tab = st.tabs(["Log in", "Create account"])
    with login_tab:
        with st.form("login_form"):
            login_email = st.text_input("Email", autocomplete="email")
            login_password = st.text_input("Password", type="password", autocomplete="current-password")
            login = st.form_submit_button("Log in", type="primary", use_container_width=True)
        if login:
            try:
                if appwrite_mode:
                    user = appwrite_auth.sign_in(login_email, login_password)
                    st.session_state["appwrite_session_secret"] = appwrite_auth.session_secret
                    st.session_state["authenticated_user"] = user
                    st.rerun()
                else:
                    user, session = auth_service.sign_in(client, login_email, login_password)
                    if user and session:
                        auth_service.save_session(st.session_state, session)
                        st.session_state["authenticated_user"] = user
                        st.rerun()
                    st.error("Sign-in did not return a session. Check your email confirmation and try again.")
            except Exception:
                st.error("Sign-in failed. Check your email and password, then try again.")
    with register_tab:
        with st.form("register_form"):
            display_name = st.text_input("Name", autocomplete="name", max_chars=80)
            register_email = st.text_input("Email address", autocomplete="email")
            register_password = st.text_input("Password", type="password", autocomplete="new-password")
            confirm_password = st.text_input("Confirm password", type="password", autocomplete="new-password")
            register = st.form_submit_button("Create account", type="primary", use_container_width=True)
        if register:
            try:
                auth_service.validate_registration(display_name, register_email, register_password, confirm_password)
                if appwrite_mode:
                    appwrite_auth.sign_up(register_email, register_password, display_name)
                    st.success("Account created. Log in to continue.")
                else:
                    user, session = auth_service.sign_up(client, register_email, register_password, display_name)
                    if session:
                        auth_service.save_session(st.session_state, session)
                        st.session_state["authenticated_user"] = user
                        st.success("Account created.")
                        st.rerun()
                    st.success("Account request received. Check your email to confirm it, then log in.")
            except ValueError as error:
                st.error(str(error))
            except Exception:
                st.error("We could not create the account. Check the details or try another email address.")
    st.markdown("</div>", unsafe_allow_html=True)
    st.stop()

user_id = authenticated_user["id"]
try:
    if local_mode:
        demo_choice = st.session_state.get("demo_choice")
        if demo_choice in ("sample", "empty"):
            if "demo_store" not in st.session_state:
                st.session_state["demo_store"] = DemoStore(
                    include_sample_data=(demo_choice == "sample")
                )
            store = st.session_state["demo_store"]
        else:
            store = None
    elif appwrite_mode:
        store = AppwriteFunctionStore(appwrite_auth)
    else:
        store = UserStore(client, user_id)
except (FileNotFoundError, sqlite3.Error, AppwriteConfigurationError):
    st.error("PaisaFlow couldn’t load your data right now. Please refresh the page and try again.")
    st.stop()
today = date.today()
current_month = today.strftime("%Y-%m")
if local_mode:
    if st.session_state.get("demo_choice") == "sample":
        sidebar_status = "**Sample demo · fictional examples**"
    elif st.session_state.get("demo_choice") == "empty":
        sidebar_status = "**Empty demo · resets when your session ends**"
    else:
        sidebar_status = "**Choose a demo to begin**"
else:
    sidebar_status = f"Signed in as **{authenticated_user.get('display_name') or authenticated_user.get('email')}**"
st.sidebar.markdown(sidebar_status)
pages = ["Welcome"] if local_mode and st.session_state.get("demo_choice") not in ("sample", "empty") else [
    "Welcome", "Dashboard", "Add transaction", "Transactions", "Budget", "Recurring", "Savings Goals"
]
if local_mode and pages == ["Welcome"] and st.session_state.get("page_navigation") != "Welcome":
    st.session_state["page_navigation"] = "Welcome"
page = st.sidebar.radio("Go to", pages, key="page_navigation")
if not local_mode and st.sidebar.button("Log out", use_container_width=True):
    try:
        if appwrite_mode:
            appwrite_auth.sign_out()
            st.session_state.pop("appwrite_session_secret", None)
        else:
            auth_service.sign_out(client)
    except Exception:
        pass
    st.session_state.pop("appwrite_session_secret", None)
    auth_service.clear_session(st.session_state)
    st.rerun()

if page == "Welcome":
    st.subheader("Your money, made easier to understand")
    st.write("PaisaFlow is a personal finance tracker. Explore the dashboard, try the tools, and see how your choices change the picture.")
    st.info("No account is needed. Demo changes stay in this browser session and reset when it ends. Please don’t enter real financial information.")
    st.markdown("### Choose how you’d like to explore")
    sample_column, empty_column = st.columns(2)
    with sample_column:
        st.markdown("#### Explore with Sample Data")
        st.caption("Start with fictional example transactions, budgets, recurring expenses, and a savings goal.")
        st.button("Explore with Sample Data", type="primary", on_click=choose_demo, args=("sample",), key="choose_sample_demo")
    with empty_column:
        st.markdown("#### Start with an Empty Demo")
        st.caption("Begin with no transactions, budgets, recurring expenses, or savings goals.")
        st.button("Start with an Empty Demo", on_click=choose_demo, args=("empty",), key="choose_empty_demo")
    st.markdown("### A quick tour")
    tour = st.columns(3)
    tour[0].markdown("**1 · Check the dashboard**\n\nSee income, spending, budget progress, and charts.")
    tour[1].markdown("**2 · Try a change**\n\nAdd a transaction or adjust a budget. The dashboard and transaction list update from your session data.")
    tour[2].markdown("**3 · Explore your plans**\n\nCreate a recurring expense or savings goal, then update or remove it from its page.")
    st.markdown("### What’s in the sidebar?")
    st.write("Use the navigation on the left to open Dashboard, Add transaction, Transactions, Budget, Recurring, and Savings Goals. On a phone, open the sidebar with the menu button.")
    if not local_mode or st.session_state.get("demo_choice") in ("sample", "empty"):
        st.button("Explore the dashboard", type="primary", on_click=open_dashboard)

elif page == "Dashboard":
    selected_month = st.sidebar.text_input("Dashboard month (YYYY-MM)", current_month, max_chars=7)
    try:
        monthly = store.list_expenses(selected_month)
        month_start = date.fromisoformat(selected_month + "-01")
        rows = store.list_expenses()
        start_week = today - timedelta(days=today.weekday())
        week_rows = [row for row in rows if start_week.isoformat() <= str(row["date"]) <= today.isoformat() and row["kind"] == "expense"]
        expenses = [row for row in monthly if row["kind"] == "expense"]
        income = [row for row in monthly if row["kind"] == "income"]
        spent, earned = sum_paise(expenses), sum_paise(income)
        budget = store.get_budget(selected_month)
    except Exception:
        st.error("That month is invalid or the dashboard could not be loaded.")
        monthly, expenses, income, week_rows = [], [], [], []
        spent = earned = 0
        budget = None
    metrics = st.columns(4)
    metrics[0].metric("Spent this month", rupees(spent))
    metrics[1].metric("Income this month", rupees(earned))
    metrics[2].metric("Spent this week", rupees(sum_paise(week_rows)))
    metrics[3].metric("Monthly budget", rupees(budget) if budget is not None else "Not set")
    if budget is not None:
        status = budget_status(spent, budget)
        st.progress(min(status["ratio"], 1.0), text=f"Monthly budget used: {status['ratio']:.0%}")
        if status["overspent"]:
            st.error(f"Over budget by {rupees(spent - budget)}.")
        elif status["warning"]:
            st.warning("You have used at least 80% of this month's budget.")
    if expenses:
        frame = pd.DataFrame(expenses)
        frame["amount"] = frame["amount_paise"] / 100
        totals = frame.groupby("category", as_index=False)["amount"].sum().sort_values("amount", ascending=False)
        exact = frame.groupby("category")["amount_paise"].sum().sort_values(ascending=False)
        st.caption(f"Highest spending category: **{exact.index[0]}** ({rupees(int(exact.iloc[0]))}).")
        left, right = st.columns(2)
        left.plotly_chart(chart_theme(px.pie(totals, names="category", values="amount", title="Category breakdown", hole=.45), theme_mode), width="stretch")
        frame["date"] = pd.to_datetime(frame["date"])
        trends = [frame.groupby("date", as_index=False)["amount"].sum().assign(Type="Expenses")]
        if income:
            income_frame = pd.DataFrame(income)
            income_frame["date"] = pd.to_datetime(income_frame["date"])
            daily_income = income_frame.groupby("date", as_index=False)["amount_paise"].sum()
            daily_income["amount"] = daily_income.pop("amount_paise") / 100
            trends.append(daily_income.assign(Type="Income"))
        right.plotly_chart(chart_theme(px.line(pd.concat(trends), x="date", y="amount", color="Type", markers=True,
                                                title="Daily cash flow this month"), theme_mode), width="stretch")
    else:
        st.info("No spending recorded for this month yet. Add a transaction to see your charts.")
    if budget is not None:
        previous = month_start.replace(year=month_start.year - 1, month=12) if month_start.month == 1 else month_start.replace(month=month_start.month - 1)
        previous_rows = store.list_expenses(previous.strftime("%Y-%m"))
        previous_spent = sum_paise(row for row in previous_rows if row["kind"] == "expense")
        st.caption(f"Previous month spending: {rupees(previous_spent)} · Change: {rupees(spent - previous_spent)}")
    try:
        cursor = date.fromisoformat(selected_month + "-01")
        months = []
        for _ in range(6):
            months.append(cursor.strftime("%Y-%m"))
            cursor = cursor.replace(year=cursor.year - 1, month=12) if cursor.month == 1 else cursor.replace(month=cursor.month - 1)
        points = [{"Month": key, "Type": "Income" if row["kind"] == "income" else "Expenses",
                   "Amount": row["amount_paise"] / 100}
                  for key in reversed(months) for row in store.list_expenses(key)]
        if points:
            chart_data = pd.DataFrame(points).groupby(["Month", "Type"], as_index=False)["Amount"].sum()
            st.plotly_chart(chart_theme(px.bar(chart_data, x="Month", y="Amount", color="Type", barmode="group",
                                                title="Monthly trend · last six months"), theme_mode), width="stretch")
    except ValueError:
        st.error("Use a valid month in YYYY-MM format.")

elif page == "Add transaction":
    st.subheader("Add a transaction")
    with st.form("add_transaction", clear_on_submit=True):
        kind = st.selectbox("Type", ["expense", "income"], format_func=str.title)
        transaction_date = st.date_input("Date", today)
        amount = st.number_input("Amount (₹)", min_value=0.01, step=0.01, format="%.2f")
        category = st.selectbox("Category", CATEGORIES if kind == "expense" else ["Salary", "Gift", "Other income"])
        description = st.text_input("Description (optional)", max_chars=200)
        submitted = st.form_submit_button("Save transaction", type="primary")
    if submitted:
        try:
            store.add_transaction(transaction_date.isoformat(), amount, category, description, kind)
            st.success("Transaction saved.")
        except Exception:
            st.error("Could not save this transaction. Check the date and amount, then try again.")

elif page == "Transactions":
    st.subheader("Transactions")
    with st.expander("Search and filters", expanded=True):
        c1, c2, c3 = st.columns(3)
        query = c1.text_input("Search description or category")
        category = c2.selectbox("Category", ["All", *CATEGORIES, "Salary", "Gift", "Other income"])
        kind = c3.selectbox("Type", ["All", "expense", "income"])
        d1, d2, a1, a2 = st.columns(4)
        use_start = d1.checkbox("Start date")
        start = d1.date_input("From", today.replace(day=1), disabled=not use_start)
        use_end = d2.checkbox("End date")
        end = d2.date_input("Through", today, disabled=not use_end)
        minimum = a1.number_input("Minimum amount (₹)", min_value=0.0, value=0.0, step=100.0)
        maximum = a2.number_input("Maximum amount (₹, 0 = no limit)", min_value=0.0, value=0.0, step=100.0)
    try:
        visible = filter_transactions(store.list_expenses(), query=query,
            start_date=start.isoformat() if use_start else None, end_date=end.isoformat() if use_end else None,
            category=category if category != "All" else None,
            minimum_paise=int(minimum * 100) if minimum else None,
            maximum_paise=int(maximum * 100) if maximum else None)
        if kind != "All":
            visible = [row for row in visible if row["kind"] == kind]
    except Exception:
        st.error("Could not apply these filters. Check your date range and amount limits.")
        visible = []
    frame = pd.DataFrame(visible)
    if not frame.empty:
        frame["Amount (INR)"] = frame["amount_paise"] / 100
        frame = frame.rename(columns={"id": "ID", "date": "Date", "kind": "Type", "category": "Category", "description": "Description"})
        frame = frame[["ID", "Date", "Type", "Category", "Description", "Amount (INR)"]]
    else:
        frame = pd.DataFrame(columns=["ID", "Date", "Type", "Category", "Description", "Amount (INR)"])
    st.download_button("Export filtered CSV", frame.to_csv(index=False).encode("utf-8-sig"), "transactions.csv", "text/csv")
    st.dataframe(frame, width="stretch", hide_index=True)
    if visible:
        choices = {f"{row['date']} · {row['kind']} · {row['category']} · {rupees(row['amount_paise'])}": row for row in visible}
        current = choices[st.selectbox("Choose a transaction to edit or delete", list(choices))]
        with st.expander("Edit selected transaction"):
            with st.form("edit_transaction"):
                edited_date = st.date_input("Date", date.fromisoformat(str(current["date"])))
                edited_amount = st.number_input("Amount (₹)", min_value=0.01, value=current["amount_paise"] / 100, step=0.01)
                edited_kind = st.selectbox("Type", ["expense", "income"], index=["expense", "income"].index(current["kind"]))
                edited_category = st.text_input("Category", current["category"])
                edited_description = st.text_input("Description", current["description"])
                if st.form_submit_button("Save changes", type="primary"):
                    try:
                        store.update_transaction(current["id"], edited_date.isoformat(), edited_amount,
                                                 edited_category, edited_description, edited_kind)
                        st.success("Transaction updated.")
                        st.rerun()
                    except Exception:
                        st.error("Could not update this transaction.")
        with st.form("delete_transaction"):
            confirmed = st.checkbox("I confirm deleting this transaction.")
            if st.form_submit_button("Delete selected transaction"):
                if confirmed:
                    store.delete_expense(current["id"])
                    st.rerun()
                else:
                    st.error("Check the confirmation box first.")
    else:
        st.info("No transactions match those filters.")

elif page == "Budget":
    st.subheader("Monthly budgets")
    selected_month = st.text_input("Month (YYYY-MM)", current_month, max_chars=7)
    try:
        current_budget = store.get_budget(selected_month)
        with st.form("monthly_budget"):
            amount = st.number_input("Overall monthly budget (₹)", min_value=0.0, value=(current_budget or 0) / 100, step=100.0)
            if st.form_submit_button("Save monthly budget", type="primary"):
                store.set_budget(selected_month, amount)
                st.success("Monthly budget saved.")
        current = {row["category"]: row["amount_paise"] for row in store.list_category_budgets(selected_month)}
        with st.form("category_budgets"):
            changes = {cat: st.number_input(f"{cat} budget (₹)", min_value=0.0,
                       value=current.get(cat, 0) / 100, step=100.0, key=f"limit_{cat}") for cat in CATEGORIES}
            if st.form_submit_button("Save category budgets"):
                for cat, value in changes.items():
                    if value > 0 or cat in current:
                        store.set_category_budget(selected_month, cat, value)
                st.success("Category budgets saved.")
        spending = {}
        for row in store.list_expenses(selected_month):
            if row["kind"] == "expense":
                spending[row["category"]] = spending.get(row["category"], 0) + row["amount_paise"]
        for row in store.list_category_budgets(selected_month):
            used = spending.get(row["category"], 0)
            status = budget_status(used, row["amount_paise"])
            st.progress(min(status["ratio"], 1), text=f"{row['category']}: {rupees(used)} of {rupees(row['amount_paise'])}")
            if status["overspent"]:
                st.error(f"{row['category']} is over its limit.")
            elif status["warning"]:
                st.warning(f"{row['category']} is close to its limit.")
    except Exception:
        st.error("Choose a valid month and amount.")

elif page == "Recurring":
    st.subheader("Recurring expenses")
    st.caption("Scheduled transactions are created when you choose to process due items.")
    if st.button("Process due recurring expenses"):
        try:
            created = store.generate_due_transactions(today.isoformat())
            st.success(f"Created {created} due transaction(s).")
        except Exception:
            st.error("Due recurring expenses could not be processed.")
    with st.form("recurring_form"):
        start = st.date_input("First expense date", today)
        amount = st.number_input("Amount (₹)", min_value=0.01, step=0.01)
        category = st.selectbox("Category", CATEGORIES)
        description = st.text_input("Description", max_chars=200)
        cadence = st.selectbox("Repeat", ["weekly", "monthly"])
        has_end = st.checkbox("Set an end date")
        end = st.date_input("Last scheduled date", today + timedelta(days=90), disabled=not has_end)
        if st.form_submit_button("Create recurring expense", type="primary"):
            try:
                store.create_recurring_rule(start.isoformat(), amount, category, description, cadence,
                                            end.isoformat() if has_end else None)
                st.success("Recurring expense saved.")
                st.rerun()
            except Exception:
                st.error("Could not create this schedule. Check the date and amount.")
    for rule in store.list_recurring_rules():
        st.write(f"**{rule['category']} · {rupees(rule['amount_paise'])} · {rule['cadence']}** — next {rule['next_due']}")
        label = "Pause" if rule["active"] else "Resume"
        if st.button(label, key=f"toggle_{rule['id']}"):
            store.set_recurring_active(rule["id"], not rule["active"])
            st.rerun()

elif page == "Savings Goals":
    st.subheader("Savings goals")
    with st.form("goal_form", clear_on_submit=True):
        name = st.text_input("Goal name")
        target = st.number_input("Target amount (₹)", min_value=0.01, step=500.0)
        saved = st.number_input("Already saved (₹)", min_value=0.0, step=100.0)
        target_day = st.date_input("Target date (optional)", value=None)
        if st.form_submit_button("Create goal", type="primary"):
            try:
                store.create_savings_goal(name, target, saved, target_day.isoformat() if target_day else None)
                st.success("Savings goal created.")
                st.rerun()
            except Exception:
                st.error("Could not create the goal. Check the name and target.")
    for goal in store.list_savings_goals():
        st.markdown(f"### {goal['name']}")
        st.progress(goal_progress(goal["saved_paise"], goal["target_paise"]),
                    text=f"{rupees(goal['saved_paise'])} saved of {rupees(goal['target_paise'])}")
        if goal["target_date"]:
            st.caption(f"Target date: {goal['target_date']}")
        with st.expander("Update goal"):
            with st.form(f"goal_{goal['id']}"):
                new_saved = st.number_input("Saved so far (₹)", min_value=0.0, value=goal["saved_paise"] / 100)
                if st.form_submit_button("Save progress"):
                    store.update_savings_goal(goal["id"], goal["name"], goal["target_paise"] / 100,
                                              new_saved, goal["target_date"])
                    st.rerun()
                confirm = st.checkbox("Confirm deletion", key=f"delete_{goal['id']}")
                if st.form_submit_button("Delete goal"):
                    if confirm:
                        store.delete_savings_goal(goal["id"])
                        st.rerun()
                    st.error("Check confirmation before deleting.")

