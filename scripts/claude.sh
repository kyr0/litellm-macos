#!/usr/bin/env bash
# Wrapper for starting Claude Code in Docker.
# Supports positional argument: ./claude.sh [DIR] [DIR=DIR]
# Falls back to WORKSPACE_DIR from .env, then current directory.
set -euo pipefail

# Parse arguments: first non-key=value arg is the directory.
TARGET_DIR=""
EXTRA_ARGS=()
for arg in "$@"; do
    if [[ "$arg" == *"="* ]]; then
        # Key=value arg (e.g. DIR=./test-workspace)
        if [[ "$arg" == DIR=* ]]; then
            TARGET_DIR="${arg#DIR=}"
        fi
        EXTRA_ARGS+=("$arg")
    elif [[ -z "$TARGET_DIR" ]]; then
        # First positional arg is the directory
        TARGET_DIR="$arg"
    else
        EXTRA_ARGS+=("$arg")
    fi
done

# Load .env if present.
ENV_FILE="${ENV_FILE:-.env}"
if [[ -f "$ENV_FILE" ]]; then
    set -a; source "$ENV_FILE"; set +a
fi

# Resolve target directory.
TARGET_DIR="${TARGET_DIR:-${WORKSPACE_DIR:-.}}"
if [[ ! -d "$TARGET_DIR" ]]; then
    echo "Directory not found: $TARGET_DIR"
    exit 1
fi
ABS_DIR="$(cd "$TARGET_DIR" && pwd)"

HOST="${HOST:-127.0.0.1}"
PORT="${PORT:-4000}"
MODEL="${LLM_MODEL:-Qwen3.6-27B-FP8}"
KEY="${LITELLM_MASTER_KEY:-local-dev-key}"

# Use custom image if available, otherwise fall back to official.
if docker image inspect claude-code-custom >/dev/null 2>&1; then
    IMAGE="claude-code-custom"
else
    IMAGE="docker/sandbox-templates:claude-code-docker"
    echo "Note: Using official image. Run make build-claude for custom image with preseeded config."
fi

echo "Starting Claude Code (Docker) in $ABS_DIR with model $MODEL using $IMAGE..."
exec docker run --rm -it \
    --add-host=host.docker.internal:host-gateway \
    -e ANTHROPIC_BASE_URL="http://host.docker.internal:$PORT" \
    -e ANTHROPIC_AUTH_TOKEN="$KEY" \
    -e ANTHROPIC_MODEL="$MODEL" \
    -e WORKDIR="/workspace" \
    -v "$ABS_DIR:/workspace" \
    -w /workspace \
    "$IMAGE" \
    claude --model "$MODEL" "${EXTRA_ARGS[@]+"${EXTRA_ARGS[@]}"}"
