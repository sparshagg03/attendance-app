---
name: new-lambda
description: Scaffold a new Python 3.12 Lambda function in backend/ with a handler, requirements.txt and a pytest test file.
argument-hint: "[function_name] [HTTP_METHOD] [/path]"
---

Create a Lambda named `$0` that serves `$1 $2`.

1. Create `backend/$0/app.py` with:
   - module-level boto3 resources,
   - a `resp(code, body, event)` helper that adds `Content-Type`, `Vary: Origin`, and `Access-Control-Allow-Origin` set to the request `Origin` only when it exactly matches an entry in the comma-separated `ALLOWED_ORIGINS` env var (copy `cors_headers` from an existing function),
   - `handler(event, context)` that reads identity ONLY from `event["requestContext"]["authorizer"]["sub"]`,
   - JSON body parsing that returns 400 on invalid JSON or a body containing `userId`.
2. Create `backend/$0/requirements.txt` (empty unless a library is needed; boto3 is already in Lambda).
3. Create `backend/tests/test_$0.py` using pytest + moto with tests for: happy path, invalid JSON -> 400, body with userId -> 400.
4. Run `python -m pytest backend/tests/test_$0.py -q` and make it pass.
5. Do NOT edit template.yaml. Print the exact SAM resource snippet (function, env vars, least-privilege policy, API event with the authorizer) for infra-engineer to add.
