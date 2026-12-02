"""GET /attendance/me returns only the caller's rows (checklist #1), newest first, last 31 days."""

from datetime import UTC, datetime

import pytest
from helpers import api_event, assert_common_headers, body_of, create_table, load
from moto import mock_aws


@pytest.fixture
def env(monkeypatch):
    with mock_aws():
        table = create_table()
        module = load("my_attendance.app", monkeypatch)
        # 2026-12-02 00:15 IST (UTC date is still Dec 1).
        fixed = datetime(2026, 12, 1, 18, 45, tzinfo=UTC)
        monkeypatch.setattr(module, "_now", lambda: fixed.astimezone(module.IST))
        yield module, table


def put(table, user, date):
    table.put_item(
        Item={
            "userId": user,
            "date": date,
            "markedAt": f"{date}T09:00:00+05:30",
            "sourceIp": "203.0.113.7",
            "userAgent": "ua",
        }
    )


def test_returns_only_callers_rows_newest_first(env):
    module, table = env
    for d in ["2026-11-20", "2026-12-02", "2026-11-25"]:
        put(table, "user-a", d)
    for d in ["2026-12-01", "2026-12-02"]:
        put(table, "user-b", d)

    r = module.handler(api_event(sub="user-a"), None)
    assert r["statusCode"] == 200
    assert_common_headers(r)
    assert body_of(r) == {
        "items": [
            {"date": "2026-12-02", "markedAt": "2026-12-02T09:00:00+05:30"},
            {"date": "2026-11-25", "markedAt": "2026-11-25T09:00:00+05:30"},
            {"date": "2026-11-20", "markedAt": "2026-11-20T09:00:00+05:30"},
        ]
    }


def test_window_is_last_31_days_ist(env):
    module, table = env
    put(table, "user-a", "2026-11-02")  # today (Dec 2 IST) minus 30 days: included
    put(table, "user-a", "2026-11-01")  # 31 days ago: excluded
    r = module.handler(api_event(sub="user-a"), None)
    assert [i["date"] for i in body_of(r)["items"]] == ["2026-11-02"]


def test_query_string_or_body_cannot_change_identity(env):
    module, table = env
    put(table, "user-b", "2026-12-01")
    ev = api_event(
        sub="user-a", body='{"userId": "user-b"}', query={"userId": "user-b"}
    )
    r = module.handler(ev, None)
    assert body_of(r) == {"items": []}


def test_missing_sub_returns_401(env):
    module, _ = env
    ev = api_event()
    ev["requestContext"]["authorizer"] = {}
    assert module.handler(ev, None)["statusCode"] == 401
