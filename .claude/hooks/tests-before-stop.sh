#!/usr/bin/env bash
# Stop / SubagentStop: if backend Python changed, unit tests must pass before Claude finishes.
# Exit 2 = Claude keeps working and sees the failure output.

input=$(cat)

# Avoid an endless loop: if this hook already sent Claude back once, let it stop.
if [[ "$(jq -r '.stop_hook_active // false' <<<"$input")" == "true" ]]; then
  exit 0
fi

cwd=$(jq -r '.cwd // "."' <<<"$input")
root=$(git -C "$cwd" rev-parse --show-toplevel 2>/dev/null) || exit 0
cd "$root" || exit 0

# Only run when backend Python files have uncommitted changes
if ! git status --porcelain --untracked-files=all -- backend | grep -q '\.py$'; then
  exit 0
fi
[[ -d backend/tests ]] || exit 0

if ! out=$(PYTHONDONTWRITEBYTECODE=1 python3 -m pytest backend/tests -q -p no:cacheprovider 2>&1); then
  echo "Unit tests are failing. Fix them before finishing:" >&2
  echo "$out" | tail -n 40 >&2
  exit 2
fi

exit 0
