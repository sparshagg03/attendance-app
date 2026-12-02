"""PreToolUse (Bash|PowerShell): block dangerous, destructive or interactive commands.

Exit code 2 blocks the command and shows the message to Claude.
Pure Python standard library, works on Windows without bash or jq.
"""
import json
import re
import subprocess
import sys

data = json.load(sys.stdin)
cmd = (data.get("tool_input") or {}).get("command", "") or ""
cwd = data.get("cwd") or "."


def block(reason: str) -> None:
    print(f"BLOCKED by guard_bash: {reason}", file=sys.stderr)
    sys.exit(2)


def git(*args: str) -> str:
    try:
        return subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True, timeout=15).stdout
    except Exception:
        return ""


# Recursive force delete (bash and PowerShell)
if re.search(r"\brm\s+-[a-zA-Z]*(rf|fr)", cmd) or re.search(r"Remove-Item\b.*-Recurse", cmd, re.I) \
        or re.search(r"\b(rmdir|rd)\s+/s", cmd, re.I):
    block("recursive delete is not allowed. Delete specific files instead.")

# Force push, or any push to main
if re.search(r"git\s+push.*(--force|\s-f(\s|$))", cmd):
    block("force push is not allowed.")
if re.search(r"git\s+push", cmd):
    branch = git("branch", "--show-current").strip()
    if branch == "main" or re.search(r"\smain(\s|$)", cmd):
        block("do not push to main. Push your branch and give the human the PR compare link.")

# Interactive commands Claude cannot answer
if re.search(r"sam(?:\.cmd)?\s+deploy.*--guided", cmd) or re.search(r"sam(?:\.cmd)?\s+pipeline\s+init", cmd):
    block("interactive command. Write samconfig.toml / pipeline.yaml instead.")

# Destructive or privileged AWS operations are for humans only
if re.search(r"sam(?:\.cmd)?\s+delete", cmd) or re.search(r"cloudformation\s+delete-stack", cmd):
    block("deleting stacks must be done by a human.")
if re.search(r"aws\s.*(delete-user-pool|delete-table|s3\s+rb|iam\s+(create-access-key|attach-user-policy|put-user-policy))", cmd):
    block("destructive or privileged AWS call. Ask the human to run it.")

# Credentials typed into a command
if re.search(r"(AKIA|ASIA)[A-Z0-9]{16}", cmd):
    block("the command contains what looks like an AWS access key.")

# Secret scan before commits
if re.search(r"git\s+commit", cmd):
    if re.search(r"(AKIA|ASIA)[A-Z0-9]{16}|aws_secret_access_key", git("diff", "--cached")):
        block("staged changes contain AWS credentials. Unstage them.")

sys.exit(0)
