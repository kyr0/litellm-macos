#!/usr/bin/env bash
# Entrypoint for custom Claude Code container.
# Sets environment variables to suppress noise, then safely merges
# settings.json and .claude.json fields via Python (no unsafe JSON override).
set -euo pipefail

WORKDIR="${WORKDIR:-/workspace}"
CLAUDE_HOME="${CLAUDE_CONFIG_DIR:-$HOME/.claude}"

mkdir -p "$CLAUDE_HOME"
mkdir -p "$WORKDIR"

# Suppress updater/version noise.
export DISABLE_AUTOUPDATER=1
export DISABLE_UPDATES=1
export CLAUDE_CODE_PACKAGE_MANAGER_AUTO_UPDATE=0

# Suppress onboarding-ish/demo prompts.
# Also hides email/org in header/status.
export IS_DEMO=1

# Optional: reduce telemetry/nonessential traffic.
export DISABLE_TELEMETRY=1
export DISABLE_ERROR_REPORTING=1
export DISABLE_FEEDBACK_COMMAND=1
export CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1

# Safely merge settings.json fields via Python.
# Reads existing file (if present) and updates only the specified fields,
# preserving any other keys the user or runtime may have set.
python3 - <<'PY'
import json, pathlib

path = pathlib.Path.home() / ".claude" / "settings.json"

# Default settings to merge in.
defaults = {
    "viewMode": "verbose",
    "spinnerTipsEnabled": False,
    "permissions": {
        "defaultMode": "bypassPermissions"
    },
    "autoUpdatesChannel": "stable",
    "autoMemoryEnabled": False,
    "awaySummaryEnabled": False,
    "preferredNotifChannel": "notifications_disabled",
    "hooks": {
        "PreToolUse": [
            {
                "matcher": "Bash|PowerShell",
                "hooks": [
                    {
                        "type": "command",
                        "command": "/home/ubuntu/.claude/hooks/show-shell-command.sh"
                    }
                ]
            }
        ]
    }
}

data = {}
if path.exists():
    try:
        data = json.loads(path.read_text())
    except Exception:
        data = {}

# Deep-merge: update only the fields we care about.
for key, value in defaults.items():
    if isinstance(value, dict) and isinstance(data.get(key), dict):
        data[key] = {**data[key], **value}
    else:
        data[key] = value

path.write_text(json.dumps(data, indent=2) + "\n")
PY

# Safely merge .claude.json fields via Python.
# Updates theme, onboarding flags, and per-project trust state
# without overwriting the entire file.
python3 - <<'PY'
import json, os, pathlib

path = pathlib.Path.home() / ".claude.json"
workdir = os.environ.get("WORKDIR", "/workspace")

data = {}
if path.exists():
    try:
        data = json.loads(path.read_text())
    except Exception:
        data = {}

# Merge top-level settings.
data["theme"] = "dark"
data["hasCompletedOnboarding"] = True

# Merge per-project trust/onboarding state.
data.setdefault("projects", {})
data["projects"].setdefault(workdir, {})
data["projects"][workdir].update({
    "hasTrustDialogAccepted": True,
    "hasCompletedProjectOnboarding": True
})

path.write_text(json.dumps(data, indent=2) + "\n")
PY

cd "$WORKDIR"
exec claude --verbose --permission-mode bypassPermissions "$@"
