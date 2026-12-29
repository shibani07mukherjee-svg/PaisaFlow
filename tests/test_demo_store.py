from threading import Thread

from expense_tracker.demo_store import DemoStore


def test_visitors_get_isolated_fictional_sample_data():
    first = DemoStore()
    second = DemoStore()
    try:
        original_count = len(first.list_expenses())
        first.add_transaction("2026-12-28", "125", "Food", "Session-only snack")
        first.set_budget("2026-12", "15000")

        assert len(first.list_expenses()) == original_count + 1
        assert len(second.list_expenses()) == original_count
        assert second.get_budget("2026-12") == 1_200_000
    finally:
        first.close()
        second.close()

    third = DemoStore()
    try:
        assert len(third.list_expenses()) == original_count
        assert third.get_budget("2026-12") == 1_200_000
    finally:
        third.close()

def test_demo_store_supports_sequential_streamlit_rerun_threads():
    store = DemoStore()
    outcomes = []

    def rerun_work():
        try:
            month_rows = store.list_expenses("2026-12")
            transaction_id = store.add_transaction(
                "2026-12-29", "125", "Food", "Threaded session transaction"
            )
            outcomes.extend((len(month_rows), transaction_id, len(store.list_expenses("2026-12"))))
        except Exception as error:  # Captured to assert a useful failure from the worker thread.
            outcomes.append(error)

    worker = Thread(target=rerun_work)
    worker.start()
    worker.join()
    store.close()

    assert outcomes == [7, 8, 8]


def test_empty_demo_starts_empty_and_stays_isolated():
    first = DemoStore(include_sample_data=False)
    second = DemoStore(include_sample_data=False)
    try:
        assert first.list_expenses() == []
        assert first.get_budget("2026-12") is None
        assert first.list_category_budgets("2026-12") == []
        assert first.list_recurring_rules() == []
        assert first.list_savings_goals() == []

        first.add_transaction("2026-12-29", "225", "Food", "Visitor example")
        assert len(first.list_expenses("2026-12")) == 1
        assert second.list_expenses("2026-12") == []
    finally:
        first.close()
        second.close()

    reset = DemoStore(include_sample_data=False)
    try:
        assert reset.list_expenses() == []
        assert reset.list_recurring_rules() == []
        assert reset.list_savings_goals() == []
    finally:
        reset.close()
