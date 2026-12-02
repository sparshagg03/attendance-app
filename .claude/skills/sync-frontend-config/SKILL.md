---
name: sync-frontend-config
description: Write frontend/src/config.json from the deployed stack outputs so the Angular app points at the right Cognito pool and API.
disable-model-invocation: true
allowed-tools: Bash(aws cloudformation describe-stacks *) Write
---

1. Read outputs: `aws cloudformation describe-stacks --stack-name attendance-app --profile attendance --region ap-south-1 --query "Stacks[0].Outputs"`.
2. Write `frontend/src/config.json`:
   ```json
   { "userPoolId": "<UserPoolId>", "userPoolClientId": "<UserPoolClientId>", "apiUrl": "<ApiUrl>" }
   ```
3. Confirm `frontend/src/config.json` is listed in .gitignore (it must never be committed).
4. Show the file contents.
