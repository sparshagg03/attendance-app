---
name: run-e2e
description: Run the end-to-end integration tests in tests_integration/ against the deployed attendance-app stack and summarise the results.
allowed-tools: Bash(python3 -m pytest *) Bash(aws cloudformation describe-stacks *)
---

1. Confirm the stack exists: `aws cloudformation describe-stacks --stack-name attendance-app --profile attendance --region ap-south-1 --query "Stacks[0].StackStatus"`.
2. Run `AWS_PROFILE=attendance python3 -m pytest tests_integration -v`.
3. Report a table: test name | PASS/FAIL | one-line reason for failures.
4. For each failure, name the likely owner (backend-dev or infra-engineer) and the file to look at.
5. Confirm the test users were deleted at the end.
