"""PreToolUse (Edit|Write): stop Claude from touching secrets or its own guardrails."""
import json
import re
import sys

data = json.load(sys.stdin)
path = ((data.get("tool_input") or {}).get("file_path", "") or "").replace("\\", "/")
name = path.rsplit("/", 1)[-1].lower()


def block(reason: str) -> None:
    print(f"BLOCKED by protect_files: {reason}", file=sys.stderr)
    sys.exit(2)


if name == ".env" or name.startswith(".env.") or name.endswith(".env"):
    block(f"{path} is a secrets file. Ask the human to edit it.")
if name.endswith((".pem", ".key")) or "credentials" in name:
    block(f"{path} looks like a key or credentials file.")
if re.search(r"/\.claude/hooks/", path) or path.endswith("/.claude/settings.json"):
    block("guardrail files (.claude/hooks, .claude/settings.json) are edited by humans only.")

sys.exit(0)
