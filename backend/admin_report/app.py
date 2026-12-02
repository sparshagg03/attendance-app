"""GET /attendance?date=YYYY-MM-DD - admin-only daily report.

Checklist #8: the authorizer context must carry isAdmin == "true" (computed by the
authorizer from an exact "admin" match in cognito:groups), else 403.
Reads the ByDate GSI (partition key date, sort key userId), following LastEvaluatedKey.
"""

import json
import os
import re
from datetime import datetime, timedelta, timezone

import boto3
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

IST = timezone(timedelta(hours=5, minutes=30))
TABLE_NAME = os.environ.get("TABLE_NAME", "")
INDEX_NAME = os.environ.get("INDEX_NAME", "ByDate")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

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
            {"level": level, "message": message, "function": "admin_report", **fields}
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


def _is_admin(authorizer):
    # Only the authorizer-computed flag counts; the groups CSV is informational.
    return authorizer.get("isAdmin") == "true"


def _valid_date(value):
    if not isinstance(value, str) or not DATE_RE.fullmatch(value):
        return False
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        return False
    return True


def handler(event, context):
    authorizer = (event.get("requestContext") or {}).get("authorizer") or {}
    sub = authorizer.get("sub")
    if not isinstance(sub, str) or not sub:
        return resp(event, 401, {"message": "Unauthorized"})
    if not _is_admin(authorizer):
        _log("WARN", "non-admin denied", sub=sub)
        return resp(event, 403, {"message": "Admin only"})

    params = event.get("queryStringParameters") or {}
    date = params.get("date")
    if date is None:
        date = _now().astimezone(IST).date().isoformat()
    elif not _valid_date(date):
        return resp(event, 400, {"message": "Invalid date, expected YYYY-MM-DD"})

    kwargs = {"IndexName": INDEX_NAME, "KeyConditionExpression": Key("date").eq(date)}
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

    out = [
        {
            "userId": i["userId"],
            "markedAt": i.get("markedAt"),
            "sourceIp": i.get("sourceIp"),
        }
        for i in items
    ]
    _log("INFO", "admin report", sub=sub, date=date, count=len(out))
    return resp(event, 200, {"date": date, "items": out})
