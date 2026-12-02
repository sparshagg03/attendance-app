"""Checklist #1, #2, #3, #11, #12 for POST /attendance."""

import base64
import json
from datetime import UTC, datetime

import pytest
from helpers import api_event, assert_common_headers, body_of, create_table, load
from moto import mock_aws


@pytest.fixture
def env(monkeypatch):
    with mock_aws():
        table = create_table()
        module = load("mark_attendance.app", monkeypatch)
        yield module, table


def freeze(module, monkeypatch, utc_dt):
    monkeypatch.setattr(module, "_now", lambda: utc_dt.astimezone(module.IST))


def test_happy_path_returns_201_with_ist_date(env, monkeypatch):
    module, table = env
    freeze(module, monkeypatch, datetime(2026, 12, 2, 4, 30, tzinfo=UTC))
    r = module.handler(api_event(sub="user-a", body=None), None)
    assert r["statusCode"] == 201
    assert_common_headers(r)
    assert body_of(r) == {"date": "2026-12-02", "markedAt": "2026-12-02T10:00:00+05:30"}
    assert table.get_item(Key={"userId": "user-a", "date": "2026-12-02"})["Item"]


@pytest.mark.parametrize("body", [None, "", "{}", "  "])
def test_empty_bodies_are_accepted(env, body):
    module, _ = env
    assert module.handler(api_event(body=body), None)["statusCode"] == 201


def test_second_call_same_day_returns_409(env, monkeypatch):
    module, table = env
    freeze(module, monkeypatch, datetime(2026, 12, 2, 4, 30, tzinfo=UTC))
    assert module.handler(api_event(), None)["statusCode"] == 201
    freeze(module, monkeypatch, datetime(2026, 12, 2, 12, 0, tzinfo=UTC))
    r = module.handler(api_event(), None)
    assert r["statusCode"] == 409
    assert_common_headers(r)
    assert body_of(r) == {"message": "Already marked today"}
    # The original record is untouched.
    item = table.get_item(Key={"userId": "user-a", "date": "2026-12-02"})["Item"]
    assert item["markedAt"] == "2026-12-02T10:00:00+05:30"


def test_next_ist_day_is_allowed(env, monkeypatch):
    module, _ = env
    freeze(module, monkeypatch, datetime(2026, 12, 2, 4, 30, tzinfo=UTC))
    assert module.handler(api_event(), None)["statusCode"] == 201
    freeze(
        module, monkeypatch, datetime(2026, 12, 2, 18, 30, tzinfo=UTC)
    )  # 00:00 IST Dec 3
    r = module.handler(api_event(), None)
    assert r["statusCode"] == 201
    assert body_of(r)["date"] == "2026-12-03"


@pytest.mark.parametrize(
    "body",
    ['{"userId": "victim"}', '{"userId": null}', '{"foo": 1, "userId": "user-a"}'],
)
def test_body_with_user_id_returns_400(env, body):
    module, table = env
    r = module.handler(api_event(body=body), None)
    assert r["statusCode"] == 400
    assert_common_headers(r)
    assert "message" in body_of(r)
    assert table.scan()["Items"] == []


def test_base64_body_with_user_id_returns_400(env):
    module, table = env
    ev = api_event(body=base64.b64encode(b'{"userId": "victim"}').decode())
    ev["isBase64Encoded"] = True
    assert module.handler(ev, None)["statusCode"] == 400
    assert table.scan()["Items"] == []


@pytest.mark.parametrize(
    "body", ["{not json", "[]", '"string"', "42", "null", '[{"userId": "x"}]']
)
def test_invalid_json_or_non_object_returns_400(env, body):
    module, table = env
    r = module.handler(api_event(body=body), None)
    assert r["statusCode"] == 400
    assert_common_headers(r)
    assert table.scan()["Items"] == []


def test_stored_user_id_comes_from_authorizer_sub(env):
    module, table = env
    body = json.dumps(
        {
            "user": "victim",
            "sub": "victim",
            "date": "2020-01-01",
            "markedAt": "2020-01-01T00:00:00Z",
            "sourceIp": "1.1.1.1",
        }
    )
    r = module.handler(api_event(sub="real-caller", body=body), None)
    assert r["statusCode"] == 201
    items = table.scan()["Items"]
    assert len(items) == 1
    assert items[0]["userId"] == "real-caller"
    assert items[0]["date"] != "2020-01-01"
    assert items[0]["sourceIp"] == "203.0.113.7"


def test_missing_authorizer_sub_returns_401(env):
    module, table = env
    ev = api_event()
    ev["requestContext"]["authorizer"] = {}
    assert module.handler(ev, None)["statusCode"] == 401
    assert table.scan()["Items"] == []


@pytest.mark.parametrize(
    "utc_dt, expected_date, expected_marked_at",
    [
        # 18:29 UTC Dec 1 is 23:59 IST Dec 1
        (
            datetime(2026, 12, 1, 18, 29, 59, tzinfo=UTC),
            "2026-12-01",
            "2026-12-01T23:59:59+05:30",
        ),
        # 18:30 UTC Dec 1 is 00:00 IST Dec 2 (UTC date is still Dec 1)
        (
            datetime(2026, 12, 1, 18, 30, 0, tzinfo=UTC),
            "2026-12-02",
            "2026-12-02T00:00:00+05:30",
        ),
        # 23:00 UTC Dec 1 is 04:30 IST Dec 2
        (
            datetime(2026, 12, 1, 23, 0, 0, tzinfo=UTC),
            "2026-12-02",
            "2026-12-02T04:30:00+05:30",
        ),
    ],
)
def test_date_and_marked_at_are_ist_at_midnight_boundary(
    env, monkeypatch, utc_dt, expected_date, expected_marked_at
):
    module, table = env
    freeze(module, monkeypatch, utc_dt)
    r = module.handler(api_event(), None)
    assert r["statusCode"] == 201
    assert body_of(r) == {"date": expected_date, "markedAt": expected_marked_at}
    item = table.get_item(Key={"userId": "user-a", "date": expected_date})["Item"]
    assert item["markedAt"] == expected_marked_at


def test_real_clock_produces_ist_offset(env):
    module, _ = env
    r = module.handler(api_event(), None)
    assert body_of(r)["markedAt"].endswith("+05:30")


def test_audit_fields_are_stored(env, monkeypatch):
    module, table = env
    freeze(module, monkeypatch, datetime(2026, 12, 2, 4, 30, tzinfo=UTC))
    ev = api_event(
        sub="user-a",
        headers={"User-Agent": "Mozilla/5.0 test"},
        source_ip="198.51.100.9",
    )
    assert module.handler(ev, None)["statusCode"] == 201
    item = table.get_item(Key={"userId": "user-a", "date": "2026-12-02"})["Item"]
    assert item == {
        "userId": "user-a",
        "date": "2026-12-02",
        "markedAt": "2026-12-02T10:00:00+05:30",
        "sourceIp": "198.51.100.9",
        "userAgent": "Mozilla/5.0 test",
    }


def test_user_agent_header_lookup_is_case_insensitive(env):
    module, table = env
    ev = api_event(headers={"USER-AGENT": "Shouty/1.0"})
    assert module.handler(ev, None)["statusCode"] == 201
    assert table.scan()["Items"][0]["userAgent"] == "Shouty/1.0"


def test_structured_log_is_json(env, capsys):
    module, _ = env
    module.handler(api_event(), None)
    lines = [line for line in capsys.readouterr().out.splitlines() if line.strip()]
    records = [json.loads(line) for line in lines]
    assert any(
        r["message"] == "attendance marked" and r["sub"] == "user-a" for r in records
    )


def test_put_item_uses_condition_expression(env, monkeypatch):
    module, _ = env
    calls = []
    real_put = module.table.put_item

    def spy(**kwargs):
        calls.append(kwargs)
        return real_put(**kwargs)

    monkeypatch.setattr(module.table, "put_item", spy)
    module.handler(api_event(), None)
    assert calls[0]["ConditionExpression"] == "attribute_not_exists(userId)"


def test_logs_contain_neither_source_ip_nor_user_agent(env, capsys):
    module, table = env
    ip, ua = "198.51.100.77", "UniqueAgentString/9.9"
    ev = api_event(headers={"User-Agent": ua}, source_ip=ip)
    assert module.handler(ev, None)["statusCode"] == 201
    assert module.handler(ev, None)["statusCode"] == 409  # duplicate path logs too
    bad = api_event(headers={"User-Agent": ua}, source_ip=ip, body='{"userId": "x"}')
    assert module.handler(bad, None)["statusCode"] == 400
    out = capsys.readouterr()
    logs = out.out + out.err
    assert ip not in logs
    assert ua not in logs
    # Still stored in the audit record.
    item = table.scan()["Items"][0]
    assert item["sourceIp"] == ip
    assert item["userAgent"] == ua
