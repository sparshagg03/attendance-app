"""PostToolUse (Edit|Write): auto-format the file Claude just changed. Never blocks."""
import json
import os
import subprocess
import sys

data = json.load(sys.stdin)
path = (data.get("tool_input") or {}).get("file_path", "") or ""
project = os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or "."


def run(args):
    try:
        subprocess.run(args, capture_output=True, timeout=60)
    except Exception:
        pass


if os.path.isfile(path):
    lower = path.lower()
    if lower.endswith(".py"):
        run([sys.executable, "-m", "ruff", "format", "--quiet", path])
        run([sys.executable, "-m", "ruff", "check", "--fix", "--quiet", path])
    elif lower.endswith((".ts", ".html", ".scss", ".json")):
        # Find the frontend folder this file belongs to (works inside worktrees too)
        norm = path.replace("\\", "/")
        if "/frontend/" in norm:
            frontend = norm.split("/frontend/")[0] + "/frontend"
            prettier = os.path.join(frontend, "node_modules", "prettier", "bin", "prettier.cjs")
            if os.path.isfile(prettier):
                # Call node directly: Windows .cmd shims can't be spawned without a shell
                run(["node", prettier, "--write", "--log-level", "silent", path])

sys.exit(0)
