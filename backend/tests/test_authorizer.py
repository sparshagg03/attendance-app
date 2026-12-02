"""Checklist #4 and #13: the authorizer accepts only valid Cognito ACCESS tokens."""

import importlib
import time
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

POOL_ID = "ap-south-1_TestPool"
CLIENT_ID = "test-client-id"
ISSUER = f"https://cognito-idp.ap-south-1.amazonaws.com/{POOL_ID}"
METHOD_ARN = "arn:aws:execute-api:ap-south-1:123456789012:abc123/prod/POST/attendance"
STAGE_ARN = "arn:aws:execute-api:ap-south-1:123456789012:abc123/prod/*"

SIGNING_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def auth(monkeypatch):
    monkeypatch.setenv("USER_POOL_ID", POOL_ID)
    monkeypatch.setenv("CLIENT_ID", CLIENT_ID)
    monkeypatch.setenv("AWS_REGION", "ap-south-1")
    module = importlib.reload(importlib.import_module("authorizer.app"))
    # No network: the JWKS lookup always returns our test public key.
    monkeypatch.setattr(
        module.jwks_client,
        "get_signing_key_from_jwt",
        lambda token: SimpleNamespace(key=SIGNING_KEY.public_key()),
    )
    return module


def make_token(key=SIGNING_KEY, **overrides):
    now = int(time.time())
    claims = {
        "sub": "user-123",
        "iss": ISSUER,
        "token_use": "access",
        "client_id": CLIENT_ID,
        "exp": now + 600,
        "iat": now,
        "cognito:groups": ["admin", "staff"],
    }
    claims.update(overrides)
    claims = {k: v for k, v in claims.items() if v is not None}
    return jwt.encode(claims, key, algorithm="RS256", headers={"kid": "test-kid"})


def event(header):
    return {"type": "TOKEN", "authorizationToken": header, "methodArn": METHOD_ARN}


def assert_denied(auth, header):
    with pytest.raises(Exception) as excinfo:
        auth.handler(event(header), None)
    assert str(excinfo.value) == "Unauthorized"


def test_valid_access_token_allows_whole_stage_with_context(auth):
    result = auth.handler(event(f"Bearer {make_token()}"), None)
    assert result["principalId"] == "user-123"
    statement = result["policyDocument"]["Statement"][0]
    assert statement == {
        "Action": "execute-api:Invoke",
        "Effect": "Allow",
        "Resource": STAGE_ARN,
    }
    assert result["context"] == {
        "sub": "user-123",
        "groups": "admin,staff",
        "isAdmin": "true",
    }
    assert all(isinstance(v, str) for v in result["context"].values())


def test_token_without_groups_gets_empty_groups_string(auth):
    result = auth.handler(
        event(f"Bearer {make_token(**{'cognito:groups': None})}"), None
    )
    assert result["context"] == {"sub": "user-123", "groups": "", "isAdmin": "false"}


def test_id_token_is_denied(auth):
    assert_denied(auth, f"Bearer {make_token(token_use='id', aud=CLIENT_ID)}")


def test_missing_token_use_is_denied(auth):
    assert_denied(auth, f"Bearer {make_token(token_use=None)}")


def test_wrong_client_id_is_denied(auth):
    assert_denied(auth, f"Bearer {make_token(client_id='some-other-client')}")


def test_expired_token_is_denied(auth):
    assert_denied(auth, f"Bearer {make_token(exp=int(time.time()) - 60)}")


def test_wrong_issuer_is_denied(auth):
    bad_iss = "https://cognito-idp.ap-south-1.amazonaws.com/ap-south-1_OtherPool"
    assert_denied(auth, f"Bearer {make_token(iss=bad_iss)}")


def test_bad_signature_is_denied(auth):
    assert_denied(auth, f"Bearer {make_token(key=OTHER_KEY)}")


def test_hs256_token_is_denied(auth):
    claims = {
        "sub": "x",
        "iss": ISSUER,
        "token_use": "access",
        "client_id": CLIENT_ID,
        "exp": int(time.time()) + 600,
    }
    token = jwt.encode(
        claims, "a-shared-secret-of-sufficient-length-123", algorithm="HS256"
    )
    assert_denied(auth, f"Bearer {token}")


@pytest.mark.parametrize(
    "header",
    [
        None,
        "",
        "Bearer",
        "Bearer ",
        "token-without-scheme",
        "Basic dXNlcjpwYXNz",
        "bearer {tok}",
        "Bearer {tok} extra",
    ],
)
def test_missing_or_non_bearer_header_is_denied(auth, header):
    if isinstance(header, str):
        header = header.replace("{tok}", make_token())
    assert_denied(auth, header)


def test_raw_token_without_bearer_prefix_is_denied(auth):
    assert_denied(auth, make_token())


def test_jwks_lookup_failure_is_denied(auth, monkeypatch):
    def boom(token):
        raise jwt.PyJWKClientError("no matching kid")

    monkeypatch.setattr(auth.jwks_client, "get_signing_key_from_jwt", boom)
    assert_denied(auth, f"Bearer {make_token()}")


def test_token_is_never_logged(auth, capsys):
    token = make_token()
    auth.handler(event(f"Bearer {token}"), None)
    with pytest.raises(Exception):
        auth.handler(event(f"Bearer {make_token(client_id='nope')}"), None)
    out = capsys.readouterr()
    assert token not in out.out + out.err
    assert token.split(".")[2] not in out.out + out.err


def test_group_containing_delimiter_cannot_grant_admin(auth):
    token = make_token(**{"cognito:groups": ["staff,admin"]})
    result = auth.handler(event(f"Bearer {token}"), None)
    assert result["context"]["isAdmin"] == "false"
    assert result["context"]["groups"] == ""


def test_delimiter_and_non_string_groups_dropped_real_groups_kept(auth):
    token = make_token(**{"cognito:groups": ["staff", "staff,admin", 7, None]})
    result = auth.handler(event(f"Bearer {token}"), None)
    assert result["context"]["groups"] == "staff"
    assert result["context"]["isAdmin"] == "false"


def test_exact_admin_group_alongside_delimiter_group(auth):
    token = make_token(**{"cognito:groups": ["admin", "a,b"]})
    result = auth.handler(event(f"Bearer {token}"), None)
    assert result["context"] == {
        "sub": "user-123",
        "groups": "admin",
        "isAdmin": "true",
    }


@pytest.mark.parametrize(
    "groups_claim", ["admin", "staff,admin", {"admin": True}, 1, True]
)
def test_non_list_groups_claim_gives_empty_groups_and_not_admin(auth, groups_claim):
    token = make_token(**{"cognito:groups": groups_claim})
    result = auth.handler(event(f"Bearer {token}"), None)
    assert result["context"]["groups"] == ""
    assert result["context"]["isAdmin"] == "false"


def test_alg_none_token_is_denied(auth):
    claims = {
        "sub": "user-123",
        "iss": ISSUER,
        "token_use": "access",
        "client_id": CLIENT_ID,
        "exp": int(time.time()) + 600,
    }
    token = jwt.encode(claims, None, algorithm="none")
    assert_denied(auth, f"Bearer {token}")


def test_token_missing_exp_is_denied(auth):
    assert_denied(auth, f"Bearer {make_token(exp=None)}")


def test_token_missing_client_id_is_denied(auth):
    assert_denied(auth, f"Bearer {make_token(client_id=None)}")


def test_token_missing_sub_is_denied(auth):
    assert_denied(auth, f"Bearer {make_token(sub=None)}")


@pytest.mark.parametrize("client_claim", [CLIENT_ID, "", None])
def test_any_token_denied_when_client_id_env_is_empty(auth, monkeypatch, client_claim):
    monkeypatch.setenv("CLIENT_ID", "")
    module = importlib.reload(auth)
    monkeypatch.setattr(
        module.jwks_client,
        "get_signing_key_from_jwt",
        lambda token: SimpleNamespace(key=SIGNING_KEY.public_key()),
    )
    assert module.CLIENT_ID == ""
    assert_denied(module, f"Bearer {make_token(client_id=client_claim)}")
