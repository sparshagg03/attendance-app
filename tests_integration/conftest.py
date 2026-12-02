"""Session fixtures for end-to-end tests against the deployed attendance-app stack.

Never prints or logs tokens, passwords or TOTP secrets.
"""

import base64
import json
import secrets
import string
import time
import uuid
from datetime import datetime, timedelta, timezone

import boto3
import pyotp
import pytest
from boto3.dynamodb.conditions import Key
from pycognito.aws_srp import AWSSRP

REGION = "ap-south-1"
STACK_NAME = "attendance-app"
IST = timezone(timedelta(hours=5, minutes=30))

_cleanup_lines = []


def today_ist() -> str:
    return datetime.now(IST).date().isoformat()


def _jwt_payload(token: str) -> dict:
    seg = token.split(".")[1]
    seg += "=" * (-len(seg) % 4)
    return json.loads(base64.urlsafe_b64decode(seg))


def _strong_password() -> str:
    alphabet = string.ascii_letters + string.digits
    core = "".join(secrets.choice(alphabet) for _ in range(20))
    return "Aa1!" + core + "#z9"


@pytest.fixture(scope="session")
def outputs():
    cfn = boto3.client("cloudformation", region_name=REGION)
    stack = cfn.describe_stacks(StackName=STACK_NAME)["Stacks"][0]
    out = {o["OutputKey"]: o["OutputValue"] for o in stack.get("Outputs", [])}
    for k in ("ApiUrl", "UserPoolId", "UserPoolClientId", "AttendanceTableName"):
        assert k in out, f"missing stack output {k}"
    out["ApiUrl"] = out["ApiUrl"].rstrip("/")
    return out


@pytest.fixture(scope="session")
def cognito():
    return boto3.client("cognito-idp", region_name=REGION)


@pytest.fixture(scope="session")
def table(outputs):
    return boto3.resource("dynamodb", region_name=REGION).Table(
        outputs["AttendanceTableName"]
    )


class E2EUser:
    def __init__(self, label, email, password):
        self.label = label
        self.email = email
        self.password = password
        self.totp_secret = None
        self.last_totp_window = None
        self.sub = None
        self.access_token = None
        self.id_token = None

    def __repr__(self):  # keep secrets out of any assertion/traceback output
        return f"E2EUser({self.label}, {self.email})"

    def totp_code(self) -> str:
        """TOTP code that never reuses a 30-second window Cognito already accepted."""
        if (
            self.last_totp_window is not None
            and int(time.time() // 30) <= self.last_totp_window
        ):
            wait = (self.last_totp_window + 1) * 30 - time.time() + 1
            if wait > 0:
                time.sleep(wait)
        self.last_totp_window = int(time.time() // 30)
        return pyotp.TOTP(self.totp_secret).now()


def _delete_rows(table, sub):
    deleted = 0
    kwargs = {"KeyConditionExpression": Key("userId").eq(sub)}
    while True:
        resp = table.query(**kwargs)
        for item in resp.get("Items", []):
            table.delete_item(Key={"userId": item["userId"], "date": item["date"]})
            deleted += 1
        if "LastEvaluatedKey" not in resp:
            return deleted
        kwargs["ExclusiveStartKey"] = resp["LastEvaluatedKey"]


@pytest.fixture(scope="session")
def users(request, outputs, cognito, table):
    pool_id = outputs["UserPoolId"]
    deleted = []
    errors = []

    def summary():
        line = "cleanup: deleted users " + (", ".join(deleted) if deleted else "(none)")
        if errors:
            line += " | errors: " + "; ".join(errors)
        _cleanup_lines.append(line)

    # Registered first, so it runs last (finalizers are LIFO).
    request.addfinalizer(summary)

    def make_cleanup(user):
        def cleanup():
            try:
                sub = user.sub
                if sub is None:
                    attrs = cognito.admin_get_user(
                        UserPoolId=pool_id, Username=user.email
                    )["UserAttributes"]
                    sub = next(a["Value"] for a in attrs if a["Name"] == "sub")
                _delete_rows(table, sub)
            except Exception as exc:  # noqa: BLE001
                errors.append(f"rows for {user.email}: {type(exc).__name__}: {exc}")
            try:
                cognito.admin_delete_user(UserPoolId=pool_id, Username=user.email)
                deleted.append(user.email)
            except Exception as exc:  # noqa: BLE001
                errors.append(f"user {user.email}: {type(exc).__name__}: {exc}")

        return cleanup

    result = {}
    for label in ("a", "b"):
        email = f"e2e-{label}-{uuid.uuid4().hex[:8]}@example.com"
        user = E2EUser(label, email, _strong_password())
        cognito.admin_create_user(
            UserPoolId=pool_id,
            Username=email,
            UserAttributes=[
                {"Name": "email", "Value": email},
                {"Name": "email_verified", "Value": "true"},
            ],
            MessageAction="SUPPRESS",
        )
        request.addfinalizer(make_cleanup(user))
        cognito.admin_set_user_password(
            UserPoolId=pool_id, Username=email, Password=user.password, Permanent=True
        )
        result[label] = user
    return result


@pytest.fixture(scope="session")
def login(outputs, cognito):
    pool_id = outputs["UserPoolId"]
    client_id = outputs["UserPoolClientId"]

    def _login(user: E2EUser) -> E2EUser:
        srp = AWSSRP(user.email, user.password, pool_id, client_id, client=cognito)
        auth_params = srp.get_auth_params()
        resp = cognito.initiate_auth(
            AuthFlow="USER_SRP_AUTH", ClientId=client_id, AuthParameters=auth_params
        )
        assert resp.get("ChallengeName") == "PASSWORD_VERIFIER", resp.get(
            "ChallengeName"
        )
        resp = cognito.respond_to_auth_challenge(
            ClientId=client_id,
            ChallengeName="PASSWORD_VERIFIER",
            ChallengeResponses=srp.process_challenge(
                resp["ChallengeParameters"], auth_params
            ),
        )
        challenge = resp.get("ChallengeName")
        username = resp.get("ChallengeParameters", {}).get(
            "USER_ID_FOR_SRP", user.email
        )
        if challenge == "MFA_SETUP":
            assoc = cognito.associate_software_token(Session=resp["Session"])
            user.totp_secret = assoc["SecretCode"]
            ver = cognito.verify_software_token(
                Session=assoc["Session"], UserCode=user.totp_code()
            )
            assert ver["Status"] == "SUCCESS", ver["Status"]
            resp = cognito.respond_to_auth_challenge(
                ClientId=client_id,
                ChallengeName="MFA_SETUP",
                Session=ver["Session"],
                ChallengeResponses={"USERNAME": username},
            )
        elif challenge == "SOFTWARE_TOKEN_MFA":
            assert user.totp_secret, "user has no TOTP secret"
            resp = cognito.respond_to_auth_challenge(
                ClientId=client_id,
                ChallengeName="SOFTWARE_TOKEN_MFA",
                Session=resp["Session"],
                ChallengeResponses={
                    "USERNAME": username,
                    "SOFTWARE_TOKEN_MFA_CODE": user.totp_code(),
                },
            )
        else:
            raise AssertionError(f"unexpected challenge {challenge!r}")
        tokens = resp["AuthenticationResult"]
        user.access_token = tokens["AccessToken"]
        user.id_token = tokens["IdToken"]
        user.sub = _jwt_payload(user.access_token)["sub"]
        return user

    return _login


@pytest.fixture(scope="session")
def user_a(users, login):
    return login(users["a"])


@pytest.fixture(scope="session")
def user_b(users, login):
    return login(users["b"])


@pytest.fixture(scope="session")
def state():
    """Shared dict for values produced by earlier tests (tests rely on file order)."""
    return {}


def pytest_terminal_summary(terminalreporter):
    for line in _cleanup_lines:
        terminalreporter.write_line(line)
