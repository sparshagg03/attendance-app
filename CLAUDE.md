# Attendance App — project rules for Claude Code

## Stack
- Frontend: Angular (frontend/), standalone components, TypeScript, aws-amplify v6 (Auth only).
- Backend: Python 3.12 Lambdas in backend/<function_name>/ (app.py + requirements.txt). Unit tests in backend/tests (pytest + moto).
- Infra: AWS SAM, template.yaml at repo root, runtime python3.12, x86_64.
- Build: `sam.cmd build`. Deploy: `sam.cmd deploy` using samconfig.toml (stack attendance-app, region ap-south-1, default AWS profile: never pass --profile).
- Never run interactive commands (`sam deploy --guided`, `sam pipeline init`). Write config files instead.

## Security rules (non-negotiable)
- Identity comes ONLY from the authorizer context `sub`. Never read a userId from the request body.
- Attendance date/time is computed server-side in IST (fixed +05:30).
- One record per user per day via DynamoDB ConditionExpression, never read-then-write.
- Authorizer accepts only Cognito ACCESS tokens (token_use == "access", client_id checked).
- Least-privilege IAM scoped to exact resource ARNs. No wildcards on resources.
- Never commit secrets, .env files or AWS keys.
- Full checklist: the `security-checklist` skill.

## Team (subagents in .claude/agents/)
| Agent | Owns | Notes |
|---|---|---|
| infra-engineer | template.yaml, samconfig.toml | ONLY agent allowed to edit template.yaml |
| backend-dev | backend/ | Runs in its own worktree |
| frontend-dev | frontend/ | Runs in its own worktree |
| devops-engineer | buildspec-*.yml, pipeline.yaml, .github/workflows/ | Runs in its own worktree |
| qa-engineer | tests_integration/ | Runs e2e tests, never edits app code |
| security-reviewer | (read-only) | Reviews diffs against the checklist |

Agents must stay inside the folders they own. If they need a change elsewhere, they say so in their final report.

## Git workflow
- Never push directly to main. Work on a branch or worktree, push the branch, then give me the PR link
  https://github.com/sparshagg03/attendance-app/compare/main...<branch-name> plus a ready-to-paste title and description.
  (gh CLI is not installed; I open PRs myself in the browser.)

## Windows environment
- Native Windows (no WSL). Your Bash tool runs in Git Bash, so use bash syntax and forward slashes.
- Use `python` (never `python3`). Use `npx` for Angular commands.
- SAM CLI on this machine is `sam.cmd` (plain `sam` is not found in Git Bash). Always type `sam.cmd` locally. In buildspecs and GitHub Actions (Linux) use plain `sam`.
- No Docker on this machine. Never use `--use-container` or `sam local`. Local Python 3.12 matches the Lambda runtime, so `sam.cmd build` works natively.
- AWS credentials come from the default profile (signed in with `aws login` or `aws configure`). If a command says the session or token expired, stop and ask the human to sign in again.
- GitHub Actions runs CI on every PR. Merging to main triggers CodePipeline.
- Run `python -m pytest backend/tests -q` before declaring backend work done.
