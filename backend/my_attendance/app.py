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
ALLOWED_ORIGIN = os.environ.get("ALLOWED_ORIGIN", "")
WINDOW_DAYS = 30

dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table(TABLE_NAME)


def _log(level, message, **fields):
    print(
        json.dumps(
            {"level": level, "message": message, "function": "my_attendance", **fields}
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


def handler(event, context):
    sub = ((event.get("requestContext") or {}).get("authorizer") or {}).get("sub")
    if not isinstance(sub, str) or not sub:
        return resp(401, {"message": "Unauthorized"})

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
        return resp(500, {"message": "Internal error"})

    out = [{"date": i["date"], "markedAt": i.get("markedAt")} for i in items]
    _log("INFO", "listed own attendance", sub=sub, count=len(out))
    return resp(200, {"items": out})
