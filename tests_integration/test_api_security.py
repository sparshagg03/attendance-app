"""End-to-end security tests against the deployed attendance API. Tests run in file order."""

import requests
from conftest import today_ist

TIMEOUT = 10
B64URL = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def _tamper(token: str) -> str:
    header, payload, sig = token.split(".")
    i = len(sig) // 2  # middle of the signature, never the last char (padding bits)
    new = next(c for c in B64URL if c != sig[i])
    return ".".join([header, payload, sig[:i] + new + sig[i + 1 :]])


def test_no_token_401(outputs):
    r = requests.get(f"{outputs['ApiUrl']}/attendance/me", timeout=TIMEOUT)
    assert r.status_code == 401, r.text


def test_id_token_401(outputs, user_a):
    r = requests.get(
        f"{outputs['ApiUrl']}/attendance/me",
        headers=_auth(user_a.id_token),
        timeout=TIMEOUT,
    )
    assert r.status_code == 401, r.text


def test_tampered_token_401(outputs, user_a):
    bad = _tamper(user_a.access_token)
    assert bad != user_a.access_token
    r = requests.get(
        f"{outputs['ApiUrl']}/attendance/me", headers=_auth(bad), timeout=TIMEOUT
    )
    assert r.status_code == 401, r.text


def test_mark_201(outputs, user_a, state):
    r = requests.post(
        f"{outputs['ApiUrl']}/attendance",
        json={},
        headers=_auth(user_a.access_token),
        timeout=TIMEOUT,
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["date"] == today_ist()
    assert body["markedAt"].endswith("+05:30"), body["markedAt"]
    state["a_marked_at"] = body["markedAt"]


def test_mark_again_409(outputs, user_a):
    r = requests.post(
        f"{outputs['ApiUrl']}/attendance",
        json={},
        headers=_auth(user_a.access_token),
        timeout=TIMEOUT,
    )
    assert r.status_code == 409, r.text
    assert r.json().get("message") == "Already marked today"


def test_body_userid_400(outputs, user_a, user_b):
    r = requests.post(
        f"{outputs['ApiUrl']}/attendance",
        json={"userId": user_b.sub},
        headers=_auth(user_a.access_token),
        timeout=TIMEOUT,
    )
    assert r.status_code == 400, r.text


def test_history_only_own(outputs, user_a, user_b, state):
    r = requests.post(
        f"{outputs['ApiUrl']}/attendance",
        json={},
        headers=_auth(user_b.access_token),
        timeout=TIMEOUT,
    )
    assert r.status_code == 201, r.text

    r = requests.get(
        f"{outputs['ApiUrl']}/attendance/me",
        headers=_auth(user_a.access_token),
        timeout=TIMEOUT,
    )
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    assert len(items) == 1, items
    assert items[0]["date"] == today_ist()
    assert items[0]["markedAt"] == state["a_marked_at"]
    assert user_b.sub not in r.text, "B's sub leaked into A's history"


def test_non_admin_report_403(outputs, user_a):
    r = requests.get(
        f"{outputs['ApiUrl']}/attendance",
        params={"date": today_ist()},
        headers=_auth(user_a.access_token),
        timeout=TIMEOUT,
    )
    assert r.status_code == 403, r.text


def test_admin_report_200(outputs, cognito, login, user_a, user_b):
    cognito.admin_add_user_to_group(
        UserPoolId=outputs["UserPoolId"], Username=user_a.email, GroupName="admin"
    )
    login(user_a)  # fresh access token carrying cognito:groups; TOTP guard applies
    r = requests.get(
        f"{outputs['ApiUrl']}/attendance",
        params={"date": today_ist()},
        headers=_auth(user_a.access_token),
        timeout=TIMEOUT,
    )
    assert r.status_code == 200, r.text
    subs = {item["userId"] for item in r.json()["items"]}
    assert user_a.sub in subs, "A missing from admin report"
    assert user_b.sub in subs, "B missing from admin report"
