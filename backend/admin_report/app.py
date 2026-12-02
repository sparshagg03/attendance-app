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
ALLOWED_ORIGIN = os.environ.get("ALLOWED_ORIGIN", "")
INDEX_NAME = os.environ.get("INDEX_NAME", "ByDate")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table(TABLE_NAME)


def _log(level, message, **fields):
    print(
        json.dumps(
            {"level": level, "message": message, "function": "admin_report", **fields}
        )
    )


def resp(code, body):
    return {
        "statusCode": code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": ALLOWED_ORIGIN,
        },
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
        return resp(401, {"message": "Unauthorized"})
    if not _is_admin(authorizer):
        _log("WARN", "non-admin denied", sub=sub)
        return resp(403, {"message": "Admin only"})

    params = event.get("queryStringParameters") or {}
    date = params.get("date")
    if date is None:
        date = _now().astimezone(IST).date().isoformat()
    elif not _valid_date(date):
        return resp(400, {"message": "Invalid date, expected YYYY-MM-DD"})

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
        return resp(500, {"message": "Internal error"})

    out = [
        {
            "userId": i["userId"],
            "markedAt": i.get("markedAt"),
            "sourceIp": i.get("sourceIp"),
        }
        for i in items
    ]
    _log("INFO", "admin report", sub=sub, date=date, count=len(out))
    return resp(200, {"date": date, "items": out})
