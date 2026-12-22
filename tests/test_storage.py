import sqlite3

import pytest

from workbench.storage import HistoryStore


@pytest.fixture
def store(tmp_path) -> HistoryStore:
    return HistoryStore(tmp_path / "history.db")


def add_team(store, calls=4, seconds=10.0):
    return store.add("team", "запит", "звіт", calls, 1000, seconds, "approved", {"level": "достатня"})


def test_summary_averages_and_positive_share(store):
    first, second = add_team(store, 4, 10.0), add_team(store, 6, 20.0)
    add_team(store, 2, 30.0)
    store.rate(first, 1)
    store.rate(second, 0)
    store.mark_saved(first, "Inbox/звіт.md")
    summary = store.summary()
    assert summary["runs"] == 3
    assert summary["avg_calls"] == 4 and summary["avg_seconds"] == 20
    assert summary["positive_share"] == 0.5
    assert summary["saved"] == 1


def test_constraints_reject_invalid_kind_and_rating(store):
    run_id = add_team(store)
    with pytest.raises(sqlite3.IntegrityError):
        store.rate(run_id, 5)
    with pytest.raises(sqlite3.IntegrityError):
        store.add("other", "запит", "", 0, 0, 0.0)


def test_list_is_newest_first_and_csv_has_header(store):
    older = add_team(store)
    newer = add_team(store)
    assert [r["id"] for r in store.list()] == [newer, older]
    header, *rows = store.export_csv().splitlines()
    assert header == "id,kind,created,input,llm_calls,tokens,seconds,stop_reason,rating,saved_path"
    assert len(rows) == 2
    assert store.get("missing") is None
