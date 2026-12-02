"""POST /attendance - mark the caller present for today (IST).

Checklist #1: identity only from the authorizer sub; a body with userId is 400.
Checklist #2: one record per user per day via a ConditionExpression (no read-then-write).
Checklist #3: date and time computed server-side in fixed IST (+05:30).
Checklist #12: markedAt, sourceIp and userAgent stored; structured JSON logs.
"""

import base64
import json
import os
from datetime import datetime, timedelta, timezone

import boto3
from botocore.exceptions import ClientError

IST = timezone(timedelta(hours=5, minutes=30))
TABLE_NAME = os.environ.get("TABLE_NAME", "")
MAX_USER_AGENT = 512

dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table(TABLE_NAME)


# --- CORS (identical copy in every function; each has its own CodeUri) ---
# Exact-match allow-list. "*" and "null" are never honoured even if configured.
_FORBIDDEN_ORIGINS = frozenset({"*", "null"})


def _parse_origins(raw):
    parts = (p.strip() for p in (raw or "").split(","))
    return frozenset(p for p in parts if p and p not in _FORBIDDEN_ORIGINS)


ALLOWED_ORIGINS = _parse_origins(os.environ.get("ALLOWED_ORIGINS"))


def _request_origin(event):
    headers = event.get("headers") if isinstance(event, dict) else None
    if not isinstance(headers, dict):
        return None
    values = [
        v for k, v in headers.items() if isinstance(k, str) and k.lower() == "origin"
    ]
    # Non-string, or several differing Origin headers (ambiguous): treat as absent.
    if not values or not all(isinstance(v, str) for v in values):
        return None
    if len(set(values)) != 1:
        return None
    return values[0]


def cors_headers(event):
    headers = {"Vary": "Origin"}
    origin = _request_origin(event)
    if origin is not None and origin in ALLOWED_ORIGINS:
        headers["Access-Control-Allow-Origin"] = origin
    return headers


def _log(level, message, **fields):
    print(
        json.dumps(
            {
                "level": level,
                "message": message,
                "function": "mark_attendance",
                **fields,
            }
        )
    )


def resp(event, code, body):
    return {
        "statusCode": code,
        "headers": {"Content-Type": "application/json", **cors_headers(event)},
        "body": json.dumps(body),
    }


def _now():
    return datetime.now(IST)


def _caller_sub(event):
    sub = ((event.get("requestContext") or {}).get("authorizer") or {}).get("sub")
    return sub if isinstance(sub, str) and sub else None


def _body_error(event):
    """Return None if the body is empty or a JSON object without userId, else an error message."""
    raw = event.get("body")
    if raw is None:
        return None
    if event.get("isBase64Encoded"):
        try:
            raw = base64.b64decode(raw).decode("utf-8")
        except (ValueError, UnicodeDecodeError):
            return "Invalid JSON body"
    if not isinstance(raw, str):
        return "Invalid JSON body"
    if raw.strip() == "":
        return None
    try:
        body = json.loads(raw)
    except ValueError:
        return "Invalid JSON body"
    if not isinstance(body, dict):
        return "Body must be a JSON object"
    if "userId" in body:
        return "userId must not be sent"
    return None


def _header(event, name):
    lname = name.lower()
    for key, value in (event.get("headers") or {}).items():
        if isinstance(key, str) and key.lower() == lname:
            return value
    return None


def handler(event, context):
    sub = _caller_sub(event)
    if not sub:
        return resp(event, 401, {"message": "Unauthorized"})

    error = _body_error(event)
    if error:
        _log("WARN", "bad request", sub=sub, reason=error)
        return resp(event, 400, {"message": error})

    # Server time only; any client-supplied time is ignored.
    now = _now().astimezone(IST)
    date = now.strftime("%Y-%m-%d")
    marked_at = now.isoformat(timespec="seconds")
    source_ip = ((event.get("requestContext") or {}).get("identity") or {}).get(
        "sourceIp"
    ) or "unknown"
    user_agent = str(_header(event, "User-Agent") or "unknown")[:MAX_USER_AGENT]

    try:
        table.put_item(
            Item={
                "userId": sub,
                "date": date,
                "markedAt": marked_at,
                "sourceIp": source_ip,
                "userAgent": user_agent,
            },
            ConditionExpression="attribute_not_exists(userId)",
        )
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code")
        if code == "ConditionalCheckFailedException":
            _log("INFO", "already marked", sub=sub, date=date)
            return resp(event, 409, {"message": "Already marked today"})
        _log("ERROR", "put_item failed", sub=sub, error=code)
        return resp(event, 500, {"message": "Internal error"})

    _log(
        "INFO",
        "attendance marked",
        sub=sub,
        date=date,
        markedAt=marked_at,
    )
    return resp(event, 201, {"date": date, "markedAt": marked_at})
