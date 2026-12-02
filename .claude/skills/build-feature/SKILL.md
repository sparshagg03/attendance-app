---
name: build-feature
description: Build a feature end to end with the agent team - backend and frontend in parallel worktrees, infra changes, security review, then a PR.
disable-model-invocation: true
argument-hint: "[feature description]"
---

Feature to build: $ARGUMENTS

Run this as the coordinator. Do not write application code yourself; delegate.

1. **Plan.** Read CLAUDE.md and the relevant code. Write a short plan: backend changes, frontend changes,
   template.yaml changes, and the API contract (method, path, request, responses) both sides will follow.
   Show me the plan and wait for my approval.
2. **Build in parallel.** In ONE message, start `backend-dev` and `frontend-dev` together (each runs in its own worktree).
   Give both the same API contract. Wait for both reports.
3. **Infra.** Start `infra-engineer` with the template.yaml changes from backend-dev's report.
4. **Review.** Start `security-reviewer` on each branch. If it says CHANGES REQUIRED, send the findings back to the owning agent and repeat.
5. **Integrate.** Create branch `feature/<short-name>` from main, merge the agent branches into it, resolve conflicts,
   run `python -m pytest backend/tests -q` and `npx ng build` (in frontend/).
6. **PR.** Push the feature branch. Give me the compare link
   (https://github.com/sparshagg03/attendance-app/compare/main...<branch>) plus a ready-to-paste PR title and
   description, including the security review verdict.
7. After I open and merge the PR, CodePipeline deploys; then I will run `/run-e2e`.
