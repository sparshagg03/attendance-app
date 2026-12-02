#!/usr/bin/env bash
# PostToolUse (Edit|Write): auto-format the file Claude just changed.
# Never blocks: always exits 0.

input=$(cat)
file=$(jq -r '.tool_input.file_path // ""' <<<"$input")
[[ -f "$file" ]] || exit 0

case "$file" in
  *.py)
    if command -v ruff >/dev/null 2>&1; then
      ruff format --quiet "$file"
      ruff check --fix --quiet "$file" || true
    fi
    ;;
  *.ts|*.html|*.scss|*.json)
    dir=$(dirname "$file")
    # Use the Angular project's prettier if it is installed
    root=$(cd "$dir" && git rev-parse --show-toplevel 2>/dev/null)
    if [[ -x "$root/frontend/node_modules/.bin/prettier" && "$file" == "$root/frontend/"* ]]; then
      "$root/frontend/node_modules/.bin/prettier" --write --log-level silent "$file"
    fi
    ;;
esac

exit 0
