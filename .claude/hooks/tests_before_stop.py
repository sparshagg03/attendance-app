"""Stop / SubagentStop: if backend Python changed, unit tests must pass before Claude finishes.

Exit code 2 keeps Claude working and shows it the failure output.
"""
import json
import os
import subprocess
import sys

data = json.load(sys.stdin)

# Avoid an endless loop: if this hook already sent Claude back once, let it stop.
if data.get("stop_hook_active"):
    sys.exit(0)

cwd = data.get("cwd") or "."


def git(*args):
    return subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True, timeout=30)


top = git("rev-parse", "--show-toplevel")
if top.returncode != 0:
    sys.exit(0)
root = top.stdout.strip()

status = git("status", "--porcelain", "--untracked-files=all", "--", "backend").stdout
if not any(line.rstrip().endswith(".py") for line in status.splitlines()):
    sys.exit(0)
if not os.path.isdir(os.path.join(root, "backend", "tests")):
    sys.exit(0)

env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
result = subprocess.run(
    [sys.executable, "-m", "pytest", "backend/tests", "-q", "-p", "no:cacheprovider"],
    cwd=root, capture_output=True, text=True, env=env, timeout=600,
)
if result.returncode != 0:
    out = (result.stdout + result.stderr).splitlines()
    print("Unit tests are failing. Fix them before finishing:", file=sys.stderr)
    print("\n".join(out[-40:]), file=sys.stderr)
    sys.exit(2)

sys.exit(0)
