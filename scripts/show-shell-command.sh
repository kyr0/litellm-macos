#!/usr/bin/env bash
# PreToolUse hook: prints every Bash/PowerShell command to stdout.
# Hook stdout is shown in the Claude Code transcript, making shell
# commands visible even when verbose mode is not enough.
set -euo pipefail

cmd="$(jq -r '.tool_input.command // empty')"
cwd="$(jq -r '.cwd // empty')"

if [ -n "$cmd" ]; then
  printf '\n>>> BASH cwd=%s\n%s\n\n' "$cwd" "$cmd"
fi
