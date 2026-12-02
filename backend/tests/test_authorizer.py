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
    assert result["context"] == {"sub": "user-123", "groups": "admin,staff"}
    assert all(isinstance(v, str) for v in result["context"].values())


def test_token_without_groups_gets_empty_groups_string(auth):
    result = auth.handler(
        event(f"Bearer {make_token(**{'cognito:groups': None})}"), None
    )
    assert result["context"] == {"sub": "user-123", "groups": ""}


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
