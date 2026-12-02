# End-to-end tests

These tests run against the **deployed** `attendance-app` stack in `ap-south-1`. They check the API's security rules: authentication, marking attendance only once per day, identity coming only from the token, history isolation and admin-only reporting.

## Prerequisites

- The `attendance-app` CloudFormation stack is deployed (the tests read its `ApiUrl`, `UserPoolId`, `UserPoolClientId` and `AttendanceTableName` outputs).
- The default AWS profile is signed in with permission to:
  - `cloudformation:DescribeStacks`
  - Cognito admin APIs: `cognito-idp:AdminCreateUser`, `AdminSetUserPassword`, `AdminAddUserToGroup`, `AdminGetUser`, `AdminDeleteUser`, `ListUsers`
  - `dynamodb:Query` and `dynamodb:DeleteItem` on the attendance table
- Python packages: `pytest boto3 requests pyotp pycognito` (see `requirements-dev.txt`).

## Run

From the repo root:

```
python -m pytest tests_integration -v
```

`tests_integration/pytest.ini` keeps this suite separate from `backend/tests`.

## Warning: these tests create and delete real users

Each run creates two real Cognito users (`e2e-a-<id>@example.com` and `e2e-b-<id>@example.com`), enrols them in TOTP MFA and writes real attendance rows. A session finalizer always deletes their attendance rows and the users, even when a test fails. The run ends with a `cleanup: deleted users ...` line. To check that nothing was left behind:

```
aws cognito-idp list-users --user-pool-id <UserPoolId> --region ap-south-1 --filter "email ^= \"e2e-\""
```

## Duration

A run takes about 25–60 seconds. Cognito rejects a TOTP code from a 30-second window it has already accepted, so the suite waits for a fresh window before user A signs in again as an admin.
