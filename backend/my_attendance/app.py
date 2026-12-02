"""GET /attendance/me - the caller's attendance for the last 31 days (IST), newest first.

Identity only from the authorizer sub (checklist #1).
"""

import json
import os
from datetime import datetime, timedelta, timezone

import boto3
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

IST = timezone(timedelta(hours=5, minutes=30))
TABLE_NAME = os.environ.get("TABLE_NAME", "")
WINDOW_DAYS = 30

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
            {"level": level, "message": message, "function": "my_attendance", **fields}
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


def handler(event, context):
    sub = ((event.get("requestContext") or {}).get("authorizer") or {}).get("sub")
    if not isinstance(sub, str) or not sub:
        return resp(event, 401, {"message": "Unauthorized"})

    cutoff = (_now().astimezone(IST).date() - timedelta(days=WINDOW_DAYS)).isoformat()
    kwargs = {
        "KeyConditionExpression": Key("userId").eq(sub) & Key("date").gte(cutoff),
        "ScanIndexForward": False,
    }
    items = []
    try:
        while True:
            page = table.query(**kwargs)
            items.extend(page.get("Items", []))
            last = page.get("LastEvaluatedKey")
            if not last:
                break
            kwargs["ExclusiveStartKey"] = last
    except ClientError as exc:
        _log(
            "ERROR",
            "query failed",
            sub=sub,
            error=exc.response.get("Error", {}).get("Code"),
        )
        return resp(event, 500, {"message": "Internal error"})

    out = [{"date": i["date"], "markedAt": i.get("markedAt")} for i in items]
    _log("INFO", "listed own attendance", sub=sub, count=len(out))
    return resp(event, 200, {"items": out})
