---
name: sam-deploy
description: Test, build and deploy the SAM stack to AWS, then print the stack outputs.
disable-model-invocation: true
argument-hint: "[optional: skip-tests]"
allowed-tools: Bash(python -m pytest *) Bash(sam.cmd validate *) Bash(sam.cmd build *) Bash(sam.cmd deploy *) Bash(aws cloudformation describe-stacks *)
---

Deploy the attendance-app stack. Stop at the first failing step and report it.

1. Unless `$ARGUMENTS` is `skip-tests`: run `python -m pytest backend/tests -q`.
2. Run `sam.cmd validate --lint`.
3. Run `sam.cmd build --use-container`.
4. Run `sam.cmd deploy --no-confirm-changeset --no-fail-on-empty-changeset` (settings come from samconfig.toml).
5. Run `aws cloudformation describe-stacks --stack-name attendance-app --profile attendance --region ap-south-1 --query "Stacks[0].Outputs"`.

Report the outputs as a table (key, value) and say whether the frontend config needs syncing (`/sync-frontend-config`).
