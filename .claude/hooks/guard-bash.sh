#!/usr/bin/env bash
# PreToolUse (Bash): block dangerous, destructive or interactive commands.
# Exit 2 = block the command and show the reason to Claude.

input=$(cat)
cmd=$(jq -r '.tool_input.command // ""' <<<"$input")
cwd=$(jq -r '.cwd // "."' <<<"$input")

block() { echo "BLOCKED by guard-bash: $1" >&2; exit 2; }

# Recursive force delete
if [[ "$cmd" =~ rm[[:space:]]+-[a-zA-Z]*(rf|fr) ]]; then
  block "recursive force delete (rm -rf) is not allowed. Delete specific files instead."
fi

# Force push, or any push while on main
if [[ "$cmd" =~ git[[:space:]]+push.*(--force|[[:space:]]-f([[:space:]]|$)) ]]; then
  block "force push is not allowed."
fi
if [[ "$cmd" =~ git[[:space:]]+push ]]; then
  branch=$(git -C "$cwd" branch --show-current 2>/dev/null)
  if [[ "$branch" == "main" || "$cmd" =~ [[:space:]]main([[:space:]]|$) ]]; then
    block "do not push to main. Push your branch and open a PR with 'gh pr create'."
  fi
fi

# Interactive commands Claude cannot answer
if [[ "$cmd" =~ sam[[:space:]]+deploy.*--guided || "$cmd" =~ sam[[:space:]]+pipeline[[:space:]]+init ]]; then
  block "interactive command. Write samconfig.toml / pipeline.yaml instead."
fi

# Destructive or privileged AWS operations are for humans only
if [[ "$cmd" =~ sam[[:space:]]+delete || "$cmd" =~ cloudformation[[:space:]]+delete-stack ]]; then
  block "deleting stacks must be done by a human."
fi
if [[ "$cmd" =~ aws[[:space:]].*(delete-user-pool|delete-table|s3[[:space:]]+rb|iam[[:space:]]+(create-access-key|attach-user-policy|put-user-policy)) ]]; then
  block "destructive or privileged AWS call. Ask the human to run it."
fi

# Credentials typed into a command
if [[ "$cmd" =~ (AKIA|ASIA)[A-Z0-9]{16} ]]; then
  block "the command contains what looks like an AWS access key."
fi

# Secret scan before commits
if [[ "$cmd" =~ git[[:space:]]+commit ]]; then
  if git -C "$cwd" diff --cached 2>/dev/null | grep -Eq '(AKIA|ASIA)[A-Z0-9]{16}|aws_secret_access_key'; then
    block "staged changes contain AWS credentials. Unstage them."
  fi
fi

exit 0
