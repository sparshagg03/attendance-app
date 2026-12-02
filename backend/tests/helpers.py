"""Shared test helpers: moto table setup and handler event builders."""

import importlib
import json

import boto3

TABLE_NAME = "attendance-test"
LOCAL_ORIGIN = "http://localhost:4200"
S3_ORIGIN = "http://attendance-web-bkt.s3-website.ap-south-1.amazonaws.com"
ALLOWED_ORIGINS = f"{LOCAL_ORIGIN},{S3_ORIGIN}"
ALLOWED_ORIGIN = LOCAL_ORIGIN  # the Origin sent by default in api_event


def create_table():
    client = boto3.client("dynamodb", region_name="ap-south-1")
    client.create_table(
        TableName=TABLE_NAME,
        BillingMode="PAY_PER_REQUEST",
        AttributeDefinitions=[
            {"AttributeName": "userId", "AttributeType": "S"},
            {"AttributeName": "date", "AttributeType": "S"},
        ],
        KeySchema=[
            {"AttributeName": "userId", "KeyType": "HASH"},
            {"AttributeName": "date", "KeyType": "RANGE"},
        ],
        GlobalSecondaryIndexes=[
            {
                "IndexName": "ByDate",
                "KeySchema": [
                    {"AttributeName": "date", "KeyType": "HASH"},
                    {"AttributeName": "userId", "KeyType": "RANGE"},
                ],
                "Projection": {"ProjectionType": "ALL"},
            }
        ],
    )
    return boto3.resource("dynamodb", region_name="ap-south-1").Table(TABLE_NAME)


def load(module_name, monkeypatch, allowed_origins=ALLOWED_ORIGINS):
    """(Re)import a handler module so module-level env vars and boto3 resources bind to moto.

    allowed_origins=None unsets ALLOWED_ORIGINS.
    """
    monkeypatch.setenv("TABLE_NAME", TABLE_NAME)
    monkeypatch.delenv("ALLOWED_ORIGIN", raising=False)
    if allowed_origins is None:
        monkeypatch.delenv("ALLOWED_ORIGINS", raising=False)
    else:
        monkeypatch.setenv("ALLOWED_ORIGINS", allowed_origins)
    module = importlib.import_module(module_name)
    return importlib.reload(module)


def api_event(
    sub="user-a",
    groups="",
    body=None,
    query=None,
    headers=None,
    source_ip="203.0.113.7",
    is_admin=None,
):
    authorizer = {"sub": sub, "groups": groups, "principalId": sub}
    if is_admin is not None:
        authorizer["isAdmin"] = is_admin
    return {
        "body": body,
        "isBase64Encoded": False,
        "headers": headers
        if headers is not None
        else {"user-agent": "pytest-agent/1.0", "Origin": ALLOWED_ORIGIN},
        "queryStringParameters": query,
        "requestContext": {
            "authorizer": authorizer,
            "identity": {"sourceIp": source_ip},
        },
    }


def body_of(response):
    return json.loads(response["body"])


def assert_common_headers(response):
    assert response["headers"]["Content-Type"] == "application/json"
    assert_cors_allowed(response, ALLOWED_ORIGIN)


def assert_cors_allowed(response, origin):
    assert response["headers"]["Vary"] == "Origin"
    assert response["headers"]["Access-Control-Allow-Origin"] == origin


def assert_cors_denied(response):
    assert response["headers"]["Vary"] == "Origin"
    assert "Access-Control-Allow-Origin" not in response["headers"]
    assert "*" not in response["headers"].values()
