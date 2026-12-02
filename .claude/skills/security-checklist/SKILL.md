---
name: security-checklist
description: The attendance app's security rules. Use when writing or reviewing Lambda handlers, the authorizer, IAM policies, API Gateway config or the Angular auth flow.
---

# Attendance app security checklist

| # | Rule | How it must be implemented |
|---|---|---|
| 1 | No one marks attendance for someone else | Identity only from `event["requestContext"]["authorizer"]["sub"]`. A body containing `userId` returns 400. |
| 2 | Once per user per day | `put_item` with `ConditionExpression="attribute_not_exists(userId)"`; `ConditionalCheckFailedException` returns 409. |
| 3 | Server time only | Date computed in the Lambda with a fixed IST timezone (+05:30). Client timestamps ignored. |
| 4 | Valid access token only | RS256 signature via Cognito JWKS, `exp`, `iss`, `token_use == "access"`, `client_id == CLIENT_ID`. Any failure raises `Exception("Unauthorized")`. |
| 5 | MFA enforced | User pool MFA = REQUIRED, software token (TOTP). |
| 6 | Verified email | Email verification on sign-up; strong password policy. |
| 7 | Attendance window (optional) | Window and weekdays in env vars; outside it returns 403. |
| 8 | Admin routes | The authorizer sets context `isAdmin` = `"true"` only on an exact `"admin"` match in the raw `cognito:groups` list; admin handlers allow only `isAdmin == "true"`, else 403. Never parse the `groups` CSV for authorization. |
| 9 | Abuse protection | API stage throttling (10 rps, burst 20). |
| 10 | Least privilege | mark_attendance: only `dynamodb:PutItem` on the table ARN; readers: only `Query`/`Scan` needed. No resource wildcards. |
| 11 | CORS | Frontend is S3 static website hosting (no CloudFront). Allowed origins = `AllowedOrigins` parameter + the bucket website URL, passed to every function as `ALLOWED_ORIGINS`. Preflight (`cors_preflight` Lambda) and every Lambda response echo the request `Origin` only on an exact match, always add `Vary: Origin`, never `*`. Accepted exception: API Gateway DEFAULT_4XX/5XX gateway responses echo the request Origin unconditionally (they cannot evaluate a list; they carry no data). OPTIONS routes (`Authorizer: NONE`) may target only `cors_preflight`, which must have no IAM data permissions and no `TABLE_NAME`. |
| 12 | Audit trail | Store `markedAt`, `sourceIp`, `userAgent`; structured logs. |
| 13 | Authorizer cache policy | Allow the whole stage (`<arn base>/*`) so a cached policy doesn't block the user's other routes. |
| 14 | Secrets | No keys, tokens or .env content in code, logs or commits. |
