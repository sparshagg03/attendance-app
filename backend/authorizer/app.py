"""API Gateway TOKEN authorizer that accepts only Cognito ACCESS tokens.

Checklist #4: RS256 signature via the Cognito JWKS, exp, iss, token_use == "access"
and client_id == CLIENT_ID. Any failure raises Exception("Unauthorized").
Checklist #13: the Allow policy covers the whole stage so a cached policy does not
block the caller's other routes. Checklist #14: the token is never logged.
"""

import json
import os

import jwt
from jwt import PyJWKClient

REGION = (
    os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION") or "ap-south-1"
)
USER_POOL_ID = os.environ.get("USER_POOL_ID", "")
CLIENT_ID = os.environ.get("CLIENT_ID", "")
ISSUER = f"https://cognito-idp.{REGION}.amazonaws.com/{USER_POOL_ID}"
JWKS_URL = f"{ISSUER}/.well-known/jwks.json"

# Module level so signing keys are cached across warm invocations.
jwks_client = PyJWKClient(JWKS_URL, cache_keys=True, max_cached_keys=16, lifespan=3600)

UNAUTHORIZED = "Unauthorized"


def _log(level, message, **fields):
    print(
        json.dumps(
            {"level": level, "message": message, "function": "authorizer", **fields}
        )
    )


def _extract_token(header):
    if not isinstance(header, str):
        raise ValueError("missing header")
    parts = header.split(" ")
    if len(parts) != 2 or parts[0] != "Bearer" or not parts[1]:
        raise ValueError("not a Bearer header")
    return parts[1]


def _verify(token):
    signing_key = jwks_client.get_signing_key_from_jwt(token)
    claims = jwt.decode(
        token,
        signing_key.key,
        algorithms=["RS256"],
        issuer=ISSUER,
        options={
            "verify_signature": True,
            "verify_exp": True,
            "verify_iss": True,
            "verify_aud": False,  # Cognito access tokens carry no aud claim
            "require": ["exp", "iss", "sub", "token_use", "client_id"],
        },
    )
    if claims.get("token_use") != "access":
        raise ValueError("token_use is not access")
    if not CLIENT_ID or claims.get("client_id") != CLIENT_ID:
        raise ValueError("client_id mismatch")
    sub = claims.get("sub")
    if not isinstance(sub, str) or not sub:
        raise ValueError("missing sub")
    return claims


def _stage_arn(method_arn):
    # arn:aws:execute-api:region:account:apiId/stage/METHOD/path -> arn...:apiId/stage/*
    parts = method_arn.split("/")
    if len(parts) < 2:
        raise ValueError("bad methodArn")
    return "/".join(parts[:2]) + "/*"


def handler(event, context):
    try:
        token = _extract_token(event.get("authorizationToken"))
        claims = _verify(token)
        resource = _stage_arn(event["methodArn"])
    except Exception as exc:  # noqa: BLE001 - every failure must become a plain 401
        _log("WARN", "authorization denied", reason=type(exc).__name__)
        raise Exception(UNAUTHORIZED) from None

    raw_groups = claims.get("cognito:groups")
    if not isinstance(raw_groups, list):
        raw_groups = []
    # Exact match on the raw claim list; downstream must authorize on isAdmin only.
    is_admin = "admin" in raw_groups
    # Informational only: drop non-strings and anything containing the delimiter,
    # so a group named "staff,admin" cannot masquerade as two groups.
    groups = [g for g in raw_groups if isinstance(g, str) and "," not in g]
    sub = claims["sub"]
    _log("INFO", "authorization allowed", sub=sub)
    return {
        "principalId": sub,
        "policyDocument": {
            "Version": "2012-10-17",
            "Statement": [
                {
                    "Action": "execute-api:Invoke",
                    "Effect": "Allow",
                    "Resource": resource,
                }
            ],
        },
        "context": {
            "sub": sub,
            "groups": ",".join(groups),
            "isAdmin": "true" if is_admin else "false",
        },
    }
