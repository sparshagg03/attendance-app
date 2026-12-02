"""Checklist #8: GET /attendance is admin only and validates the date."""

from datetime import UTC, datetime

import pytest
from helpers import api_event, assert_common_headers, body_of, create_table, load
from moto import mock_aws


@pytest.fixture
def env(monkeypatch):
    with mock_aws():
        table = create_table()
        module = load("admin_report.app", monkeypatch)
        # 2026-12-02 00:15 IST (UTC date is still Dec 1).
        fixed = datetime(2026, 12, 1, 18, 45, tzinfo=UTC)
        monkeypatch.setattr(module, "_now", lambda: fixed.astimezone(module.IST))
        yield module, table


def put(table, user, date, ip="203.0.113.7"):
    table.put_item(
        Item={
            "userId": user,
            "date": date,
            "markedAt": f"{date}T09:00:00+05:30",
            "sourceIp": ip,
            "userAgent": "ua",
        }
    )


@pytest.mark.parametrize(
    "groups", ["", "staff", "administrators", "admins,staff", "Admin", None]
)
def test_non_admin_gets_403(env, groups):
    module, table = env
    put(table, "user-b", "2026-12-02")
    r = module.handler(
        api_event(sub="user-a", groups=groups, query={"date": "2026-12-02"}), None
    )
    assert r["statusCode"] == 403
    assert_common_headers(r)
    assert body_of(r) == {"message": "Admin only"}


def test_admin_gets_that_dates_rows(env):
    module, table = env
    put(table, "user-a", "2026-11-30", ip="198.51.100.1")
    put(table, "user-b", "2026-11-30", ip="198.51.100.2")
    put(table, "user-c", "2026-12-01")
    r = module.handler(
        api_event(
            sub="boss",
            groups="staff,admin",
            is_admin="true",
            query={"date": "2026-11-30"},
        ),
        None,
    )
    assert r["statusCode"] == 200
    assert_common_headers(r)
    assert body_of(r) == {
        "date": "2026-11-30",
        "items": [
            {
                "userId": "user-a",
                "markedAt": "2026-11-30T09:00:00+05:30",
                "sourceIp": "198.51.100.1",
            },
            {
                "userId": "user-b",
                "markedAt": "2026-11-30T09:00:00+05:30",
                "sourceIp": "198.51.100.2",
            },
        ],
    }


@pytest.mark.parametrize("query", [None, {}])
def test_date_defaults_to_today_ist(env, query):
    module, table = env
    put(table, "user-a", "2026-12-01")
    put(table, "user-b", "2026-12-02")
    r = module.handler(
        api_event(sub="boss", groups="admin", is_admin="true", query=query), None
    )
    assert r["statusCode"] == 200
    body = body_of(r)
    assert body["date"] == "2026-12-02"
    assert [i["userId"] for i in body["items"]] == ["user-b"]


@pytest.mark.parametrize(
    "date",
    [
        "2026-13-01",
        "2026-02-30",
        "2026-1-1",
        "20261201",
        "not-a-date",
        "2026-12-01x",
        "",
        "2026-12-01\n",
    ],
)
def test_bad_date_returns_400(env, date):
    module, _ = env
    r = module.handler(
        api_event(sub="boss", groups="admin", is_admin="true", query={"date": date}),
        None,
    )
    assert r["statusCode"] == 400
    assert_common_headers(r)
    assert "message" in body_of(r)


def test_non_admin_with_bad_date_still_gets_403(env):
    module, _ = env
    r = module.handler(api_event(groups="staff", query={"date": "garbage"}), None)
    assert r["statusCode"] == 403


def test_paginates_through_last_evaluated_key(env, monkeypatch):
    module, _ = env
    pages = [
        {
            "Items": [{"userId": "u1", "markedAt": "m1", "sourceIp": "i1"}],
            "LastEvaluatedKey": {"k": 1},
        },
        {"Items": [{"userId": "u2", "markedAt": "m2", "sourceIp": "i2"}]},
    ]
    calls = []

    def fake_query(**kwargs):
        calls.append(dict(kwargs))
        return pages[len(calls) - 1]

    monkeypatch.setattr(module.table, "query", fake_query)
    r = module.handler(
        api_event(groups="admin", is_admin="true", query={"date": "2026-12-02"}), None
    )
    assert [i["userId"] for i in body_of(r)["items"]] == ["u1", "u2"]
    assert calls[0]["IndexName"] == "ByDate"
    assert "ExclusiveStartKey" not in calls[0]
    assert calls[1]["ExclusiveStartKey"] == {"k": 1}


@pytest.mark.parametrize(
    "groups, is_admin",
    [
        ("admin", None),  # groups CSV alone is not enough
        ("staff,admin", None),  # the delimiter-injection case
        ("admin", "false"),
        ("admin", "True"),
        ("admin", "TRUE"),
        ("admin", "1"),
        ("admin", "yes"),
        ("admin", ""),
        ("admin", True),
    ],
)
def test_403_unless_is_admin_is_exactly_true(env, groups, is_admin):
    module, table = env
    put(table, "user-b", "2026-12-02")
    r = module.handler(
        api_event(groups=groups, is_admin=is_admin, query={"date": "2026-12-02"}), None
    )
    assert r["statusCode"] == 403
    assert body_of(r) == {"message": "Admin only"}


def test_is_admin_true_is_authorized_even_without_groups(env):
    module, _ = env
    r = module.handler(
        api_event(groups="", is_admin="true", query={"date": "2026-12-02"}), None
    )
    assert r["statusCode"] == 200
