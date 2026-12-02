"""Checklist #11: CORS from an exact allow-list (ALLOWED_ORIGINS), never "*".

Covers mark_attendance, my_attendance, admin_report (success and error responses)
and the cors_preflight function.
"""

import json

import pytest
from helpers import (
    ALLOWED_ORIGINS,
    LOCAL_ORIGIN,
    S3_ORIGIN,
    api_event,
    assert_cors_allowed,
    assert_cors_denied,
    create_table,
    load,
)
from moto import mock_aws

API_MODULES = ["mark_attendance.app", "my_attendance.app", "admin_report.app"]
ALL_MODULES = API_MODULES + ["cors_preflight.app"]

ALLOWED = [LOCAL_ORIGIN, S3_ORIGIN]
DENIED = [
    "http://evil.example",
    "http://localhost:4201",
    "http://localhost:4200/",
    "HTTP://LOCALHOST:4200",
    "http://localhost:4200.evil.example",
    "https://localhost:4200",
    " http://localhost:4200",
    "http://localhost:4200,http://evil.example",
    "null",
    "*",
    "",
]


def _with_origin(event, headers):
    event["headers"] = headers
    return event


def success_event(module_name, headers):
    if module_name == "admin_report.app":
        ev = api_event(groups="admin", is_admin="true", query={"date": "2026-12-02"})
    else:
        ev = api_event()
    return _with_origin(ev, headers)


def error_event(module_name, headers):
    """An event each function rejects: 400 (userId in body), 401 (no sub), 403 (not admin)."""
    if module_name == "mark_attendance.app":
        ev = api_event(body='{"userId": "victim"}')
    elif module_name == "my_attendance.app":
        ev = api_event()
        ev["requestContext"]["authorizer"] = {}
    else:
        ev = api_event(groups="staff", query={"date": "2026-12-02"})
    return _with_origin(ev, headers)


EXPECTED = {
    "mark_attendance.app": (201, 400),
    "my_attendance.app": (200, 401),
    "admin_report.app": (200, 403),
}


@pytest.fixture
def loader(monkeypatch):
    with mock_aws():
        create_table()

        def _load(module_name, allowed_origins=ALLOWED_ORIGINS):
            return load(module_name, monkeypatch, allowed_origins)

        yield _load


@pytest.fixture
def loader_unset(monkeypatch):
    with mock_aws():
        create_table()
        yield lambda name: load(name, monkeypatch, None)


# --- Lambdas behind the authorizer: success and error responses ---------------


@pytest.mark.parametrize("module_name", API_MODULES)
@pytest.mark.parametrize("origin", ALLOWED)
@pytest.mark.parametrize("kind", ["success", "error"])
def test_allowed_origin_is_echoed(loader, module_name, origin, kind):
    module = loader(module_name)
    build = success_event if kind == "success" else error_event
    r = module.handler(build(module_name, {"Origin": origin}), None)
    ok, err = EXPECTED[module_name]
    assert r["statusCode"] == (ok if kind == "success" else err)
    assert_cors_allowed(r, origin)


def test_mark_attendance_409_echoes_allowed_origin(loader):
    module = loader("mark_attendance.app")
    ev = success_event("mark_attendance.app", {"Origin": S3_ORIGIN})
    assert module.handler(ev, None)["statusCode"] == 201
    r = module.handler(ev, None)
    assert r["statusCode"] == 409
    assert_cors_allowed(r, S3_ORIGIN)


@pytest.mark.parametrize("module_name", API_MODULES)
@pytest.mark.parametrize("origin", DENIED)
@pytest.mark.parametrize("kind", ["success", "error"])
def test_unknown_origin_is_not_echoed(loader, module_name, origin, kind):
    module = loader(module_name)
    build = success_event if kind == "success" else error_event
    r = module.handler(build(module_name, {"Origin": origin}), None)
    ok, err = EXPECTED[module_name]
    # CORS never changes the business outcome, only the header.
    assert r["statusCode"] == (ok if kind == "success" else err)
    assert_cors_denied(r)


@pytest.mark.parametrize("module_name", API_MODULES)
@pytest.mark.parametrize(
    "headers", [{}, {"user-agent": "x"}, None], ids=["empty", "no-origin", "None"]
)
def test_missing_origin_or_headers_none(loader, module_name, headers):
    module = loader(module_name)
    for build in (success_event, error_event):
        r = module.handler(build(module_name, headers), None)
        assert_cors_denied(r)


@pytest.mark.parametrize("module_name", API_MODULES)
def test_headers_key_missing_entirely(loader, module_name):
    module = loader(module_name)
    ev = success_event(module_name, {})
    del ev["headers"]
    assert_cors_denied(module.handler(ev, None))


@pytest.mark.parametrize("module_name", ALL_MODULES)
@pytest.mark.parametrize("key", ["origin", "ORIGIN", "oRiGiN"])
def test_origin_header_key_is_case_insensitive(loader, module_name, key):
    module = loader(module_name)
    r = module.handler(success_event(module_name, {key: LOCAL_ORIGIN}), None)
    assert_cors_allowed(r, LOCAL_ORIGIN)


@pytest.mark.parametrize("module_name", ALL_MODULES)
def test_conflicting_origin_headers_are_not_echoed(loader, module_name):
    module = loader(module_name)
    headers = {"Origin": "http://evil.example", "origin": LOCAL_ORIGIN}
    assert_cors_denied(module.handler(success_event(module_name, headers), None))


@pytest.mark.parametrize("module_name", ALL_MODULES)
@pytest.mark.parametrize("value", [123, None, [LOCAL_ORIGIN], {"a": 1}])
def test_non_string_origin_is_not_echoed(loader, module_name, value):
    module = loader(module_name)
    assert_cors_denied(
        module.handler(success_event(module_name, {"Origin": value}), None)
    )


@pytest.mark.parametrize("module_name", API_MODULES)
def test_old_allowed_origin_env_var_is_ignored(loader, monkeypatch, module_name):
    monkeypatch.setenv("ALLOWED_ORIGIN", "http://evil.example")
    module = loader(module_name, allowed_origins="")
    assert not hasattr(module, "ALLOWED_ORIGIN")
    r = module.handler(
        success_event(module_name, {"Origin": "http://evil.example"}), None
    )
    assert_cors_denied(r)


# --- ALLOWED_ORIGINS parsing ---------------------------------------------------


@pytest.mark.parametrize("module_name", ALL_MODULES)
def test_allowed_origins_parsing_strips_and_drops_empty(loader, module_name):
    module = loader(
        module_name, allowed_origins="http://a.example, ,http://b.example ,,"
    )
    assert module.ALLOWED_ORIGINS == frozenset({"http://a.example", "http://b.example"})
    for origin in ("http://a.example", "http://b.example"):
        assert_cors_allowed(
            module.handler(success_event(module_name, {"Origin": origin}), None), origin
        )
    for origin in ("", " ", "http://a.example ", " http://b.example", LOCAL_ORIGIN):
        assert_cors_denied(
            module.handler(success_event(module_name, {"Origin": origin}), None)
        )


@pytest.mark.parametrize("module_name", ALL_MODULES)
@pytest.mark.parametrize("raw", ["", "   ", ",", " , ,"])
def test_empty_allowed_origins_echoes_nothing(loader, module_name, raw):
    module = loader(module_name, allowed_origins=raw)
    assert module.ALLOWED_ORIGINS == frozenset()
    for origin in ALLOWED + DENIED:
        assert_cors_denied(
            module.handler(success_event(module_name, {"Origin": origin}), None)
        )


@pytest.mark.parametrize("module_name", ALL_MODULES)
def test_unset_allowed_origins_echoes_nothing(loader_unset, module_name):
    module = loader_unset(module_name)
    assert module.ALLOWED_ORIGINS == frozenset()
    for origin in ALLOWED:
        assert_cors_denied(
            module.handler(success_event(module_name, {"Origin": origin}), None)
        )


@pytest.mark.parametrize("module_name", ALL_MODULES)
def test_wildcard_and_null_in_config_are_never_honoured(loader, module_name):
    module = loader(module_name, allowed_origins="*,null," + LOCAL_ORIGIN)
    assert module.ALLOWED_ORIGINS == frozenset({LOCAL_ORIGIN})
    for origin in ("*", "null", "http://evil.example"):
        assert_cors_denied(
            module.handler(success_event(module_name, {"Origin": origin}), None)
        )


def test_cors_helper_copies_are_identical():
    """Each function has its own CodeUri, so the helper is copied; keep it in sync."""
    from conftest import BACKEND_DIR

    def block(name):
        src = (BACKEND_DIR / name.split(".")[0] / "app.py").read_text(encoding="utf-8")
        start = src.index("# --- CORS")
        end = src.index("\n\n\ndef ", src.index("def cors_headers"))
        return src[start:end]

    blocks = {name: block(name) for name in ALL_MODULES}
    assert len(set(blocks.values())) == 1, blocks.keys()


# --- cors_preflight ------------------------------------------------------------


def preflight_event(headers):
    return {
        "httpMethod": "OPTIONS",
        "resource": "/attendance",
        "headers": headers,
        "requestContext": {"identity": {"sourceIp": "203.0.113.7"}},
        "body": None,
    }


@pytest.mark.parametrize("origin", ALLOWED)
@pytest.mark.parametrize("key", ["Origin", "origin"])
def test_preflight_allowed_origin_gets_full_header_set(loader, origin, key):
    module = loader("cors_preflight.app")
    r = module.handler(
        preflight_event({key: origin, "Access-Control-Request-Method": "POST"}),
        None,
    )
    assert r["statusCode"] == 204
    assert r["body"] == ""
    assert r["headers"] == {
        "Vary": "Origin",
        "Access-Control-Allow-Origin": origin,
        "Access-Control-Allow-Methods": "GET,POST,OPTIONS",
        "Access-Control-Allow-Headers": "Authorization,Content-Type",
        "Access-Control-Max-Age": "600",
    }


@pytest.mark.parametrize("origin", DENIED)
def test_preflight_unknown_origin_gets_only_vary(loader, origin):
    module = loader("cors_preflight.app")
    r = module.handler(preflight_event({"Origin": origin}), None)
    assert r["statusCode"] == 204
    assert r["body"] == ""
    assert r["headers"] == {"Vary": "Origin"}


@pytest.mark.parametrize("headers", [{}, None, {"user-agent": "x"}])
def test_preflight_missing_origin_gets_only_vary(loader, headers):
    module = loader("cors_preflight.app")
    r = module.handler(preflight_event(headers), None)
    assert r == {"statusCode": 204, "headers": {"Vary": "Origin"}, "body": ""}


def test_preflight_event_without_headers_key(loader):
    module = loader("cors_preflight.app")
    r = module.handler({"httpMethod": "OPTIONS"}, None)
    assert r == {"statusCode": 204, "headers": {"Vary": "Origin"}, "body": ""}


def test_preflight_makes_no_aws_calls(loader, monkeypatch):
    import boto3

    def boom(*a, **k):
        raise AssertionError("cors_preflight must not call AWS")

    monkeypatch.setattr(boto3, "client", boom)
    monkeypatch.setattr(boto3, "resource", boom)
    module = loader("cors_preflight.app")
    assert not hasattr(module, "boto3")
    assert (
        module.handler(preflight_event({"Origin": LOCAL_ORIGIN}), None)["statusCode"]
        == 204
    )


@pytest.mark.parametrize(
    "origin, allowed", [(LOCAL_ORIGIN, True), ("http://evil.example", False)]
)
def test_preflight_logs_structured_origin_and_decision(loader, capsys, origin, allowed):
    module = loader("cors_preflight.app")
    module.handler(preflight_event({"Origin": origin}), None)
    records = [
        json.loads(line)
        for line in capsys.readouterr().out.splitlines()
        if line.strip()
    ]
    rec = [r for r in records if r.get("message") == "cors preflight"][-1]
    assert rec["function"] == "cors_preflight"
    assert rec["origin"] == origin
    assert rec["allowed"] is allowed


def test_preflight_log_truncates_huge_origin(loader, capsys):
    module = loader("cors_preflight.app")
    module.handler(preflight_event({"Origin": "http://x" + "a" * 5000}), None)
    rec = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert len(rec["origin"]) == 256
    assert rec["allowed"] is False
