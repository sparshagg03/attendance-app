#!/usr/bin/env bash
# PreToolUse (Edit|Write): stop Claude from touching secrets or its own guardrails.

input=$(cat)
file=$(jq -r '.tool_input.file_path // ""' <<<"$input")

block() { echo "BLOCKED by protect-files: $1" >&2; exit 2; }

case "$file" in
  *.env|*.env.*|*/.env)            block "$file is a secrets file. Ask the human to edit it." ;;
  *.pem|*.key|*credentials*)       block "$file looks like a key or credentials file." ;;
  */.claude/hooks/*|*/.claude/settings.json)
                                   block "guardrail files (.claude/hooks, .claude/settings.json) are edited by humans only." ;;
esac

exit 0
