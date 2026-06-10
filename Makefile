SHELL := /bin/bash

ENV_FILE ?= .env
CONFIG ?= config.yaml

.PHONY: start stop restart status health test logs clean db-start db-stop db-status db-clean db-setup db-migrate e2e-test e2e-voice e2e-image e2e-video e2e-audio setup-claude build-claude claude setup-hermes setup-hermes-full generate-hermes-config hermes hermes-containers

models:
	@ENV_FILE="$(ENV_FILE)" bash -lc '\
		set -euo pipefail; \
		if [[ -f "$$ENV_FILE" ]]; then set -a; source "$$ENV_FILE"; set +a; fi; \
		HOST="$${HOST:-127.0.0.1}"; \
		PORT="$${PORT:-4000}"; \
		KEY="$${LITELLM_MASTER_KEY:-local-dev-key}"; \
		curl -s "http://$$HOST:$$PORT/v1/models" \
		-H "Authorization: Bearer $$KEY" | python3 -m json.tool; \
	'

start:
	@ENV_FILE="$(ENV_FILE)" CONFIG="$(CONFIG)" bash -lc '\
		set -euo pipefail; \
		if [[ -f "$$ENV_FILE" ]]; then set -a; source "$$ENV_FILE"; set +a; fi; \
		HOST="$${HOST:-127.0.0.1}"; \
		PORT="$${PORT:-4000}"; \
		LITELLM_BIN="$${LITELLM_BIN:-litellm}"; \
		mkdir -p .run logs; \
		if [[ -f .run/litellm.pid ]] && kill -0 "$$(cat .run/litellm.pid)" 2>/dev/null; then \
			echo "LiteLLM already running: PID $$(cat .run/litellm.pid)"; \
			exit 0; \
		fi; \
		if [[ ! -f "$$CONFIG" ]]; then \
			echo "Missing config file: $$CONFIG"; \
			exit 1; \
		fi; \
		echo "Starting LiteLLM on http://$$HOST:$$PORT"; \
		nohup "$$LITELLM_BIN" --config "$$CONFIG" --host "$$HOST" --port "$$PORT" > logs/litellm.log 2>&1 & \
		echo $$! > .run/litellm.pid; \
		echo "PID: $$(cat .run/litellm.pid)"; \
		echo "Log: logs/litellm.log"; \
	'

stop:
	@bash -lc '\
		set -euo pipefail; \
		if [[ -f .run/litellm.pid ]] && kill -0 "$$(cat .run/litellm.pid)" 2>/dev/null; then \
			PID="$$(cat .run/litellm.pid)"; \
			echo "Stopping LiteLLM: PID $$PID"; \
			kill "$$PID"; \
			for i in {1..30}; do \
				if ! kill -0 "$$PID" 2>/dev/null; then \
					rm -f .run/litellm.pid; \
					echo "Stopped"; \
					exit 0; \
				fi; \
				sleep 0.2; \
			done; \
			echo "Force killing LiteLLM"; \
			kill -9 "$$PID" 2>/dev/null || true; \
			rm -f .run/litellm.pid; \
			echo "Stopped"; \
		else \
			echo "LiteLLM not running"; \
			rm -f .run/litellm.pid; \
		fi; \
	'

restart: stop start

status:
	@ENV_FILE="$(ENV_FILE)" bash -lc '\
		set -euo pipefail; \
		if [[ -f "$$ENV_FILE" ]]; then set -a; source "$$ENV_FILE"; set +a; fi; \
		HOST="$${HOST:-127.0.0.1}"; \
		PORT="$${PORT:-4000}"; \
		if [[ -f .run/litellm.pid ]] && kill -0 "$$(cat .run/litellm.pid)" 2>/dev/null; then \
			echo "LiteLLM running"; \
			echo "PID: $$(cat .run/litellm.pid)"; \
			echo "URL: http://$$HOST:$$PORT"; \
		else \
			echo "LiteLLM not running"; \
			exit 1; \
		fi; \
	'

health:
	@ENV_FILE="$(ENV_FILE)" bash -lc '\
		set -euo pipefail; \
		if [[ -f "$$ENV_FILE" ]]; then set -a; source "$$ENV_FILE"; set +a; fi; \
		HOST="$${HOST:-127.0.0.1}"; \
		PORT="$${PORT:-4000}"; \
		BASE_URL="http://$$HOST:$$PORT"; \
		echo "Waiting for LiteLLM to be ready..."; \
		for i in {1..30}; do \
			if curl -fsS "$$BASE_URL/health/liveliness" >/dev/null 2>&1; then \
				break; \
			fi; \
			sleep 1; \
		done; \
		echo "Liveliness:"; \
		curl -fsS "$$BASE_URL/health/liveliness"; \
		echo; \
		echo "Readiness:"; \
		curl -fsS "$$BASE_URL/health/readiness"; \
		echo; \
	'

test:
	@ENV_FILE="$(ENV_FILE)" bash -lc '\
		set -euo pipefail; \
		if [[ -f "$$ENV_FILE" ]]; then set -a; source "$$ENV_FILE"; set +a; fi; \
		HOST="$${HOST:-127.0.0.1}"; \
		PORT="$${PORT:-4000}"; \
		BASE_URL="http://$$HOST:$$PORT"; \
		MODEL="$${LLM_MODEL:-Qwen3.6-27B-FP8}"; \
		KEY="$${LITELLM_MASTER_KEY:-sk-litellm-local}"; \
		curl -fsS "$$BASE_URL/v1/chat/completions" \
			-H "Authorization: Bearer $$KEY" \
			-H "Content-Type: application/json" \
			-d "{\"model\":\"$$MODEL\",\"messages\":[{\"role\":\"user\",\"content\":\"Return exactly: ok\"}],\"max_tokens\":16}" \
			| python3 -m json.tool; \
	'

logs:
	@tail -f logs/litellm.log

clean:
	@rm -rf .run logs

##
# Database (PostgreSQL) targets
##

# Full setup: install deps, create container, start it, run migrations
db-setup:
	@ENV_FILE="$(ENV_FILE)" bash -lc '\
		set -euo pipefail; \
		if [[ -f "$$ENV_FILE" ]]; then set -a; source "$$ENV_FILE"; set +a; fi; \
		DB_CONTAINER="$${DB_CONTAINER:-litellm-postgres}"; \
		echo "Removing existing container "$$DB_CONTAINER" if present..."; \
		docker rm -f "$$DB_CONTAINER" 2>/dev/null || true; \
		echo "Installing libpq via Homebrew..."; \
		brew install libpq; \
		brew link --force libpq; \
		DB_NAME="$${DB_NAME:-litellm}"; \
		DB_USER="$${DB_USER:-litellm}"; \
		DB_PASSWORD="$${DB_PASSWORD:-litellm}"; \
		DB_PORT="$${DB_PORT:-54329}"; \
		echo "Setting up PostgreSQL container "$$DB_CONTAINER""; \
		docker run -d \
			--name "$$DB_CONTAINER" \
			-e POSTGRES_USER="$$DB_USER" \
			-e POSTGRES_PASSWORD="$$DB_PASSWORD" \
			-e POSTGRES_DB="$$DB_NAME" \
			-p "$$DB_PORT":5432 \
			postgres:16; \
		echo "PostgreSQL container created"; \
		LITELLM_TOOLS="$$HOME/.local/share/uv/tools/litellm"; \
		echo "Installing prisma..."; \
		uv pip install \
			--python "$$LITELLM_TOOLS/bin/python" \
			prisma; \
		echo "Generating Prisma client..."; \
		PATH="$$LITELLM_TOOLS/bin:$$PATH" \
			"$$LITELLM_TOOLS/bin/prisma" generate \
			--schema "$$LITELLM_TOOLS/lib/python3.13/site-packages/litellm_proxy_extras/schema.prisma"; \
		echo "Prisma client generated"; \
	'
	@echo "Starting database container..."; \
	$(MAKE) db-start; \
	$(MAKE) db-migrate

# Run Prisma migrations to create/update database tables
db-migrate:
	@ENV_FILE="$(ENV_FILE)" bash -lc '\
		set -euo pipefail; \
		if [[ -f "$$ENV_FILE" ]]; then set -a; source "$$ENV_FILE"; set +a; fi; \
		DATABASE_URL="$${DATABASE_URL:-postgresql://litellm:litellm@127.0.0.1:54329/litellm}"; \
		LITELLM_TOOLS="$$HOME/.local/share/uv/tools/litellm"; \
		SCHEMA="$$LITELLM_TOOLS/lib/python3.13/site-packages/litellm_proxy_extras/schema.prisma"; \
		echo "Running Prisma migrations..."; \
		export DATABASE_URL; \
		PATH="$$LITELLM_TOOLS/bin:$$PATH" \
			"$$LITELLM_TOOLS/bin/prisma" db push \
			--schema "$$SCHEMA" \
			--accept-data-loss; \
		echo "Database tables created/updated"; \
	'

db-start:
	@ENV_FILE="$(ENV_FILE)" bash -lc '\
		set -euo pipefail; \
		if [[ -f "$$ENV_FILE" ]]; then set -a; source "$$ENV_FILE"; set +a; fi; \
		DB_CONTAINER="$${DB_CONTAINER:-litellm-postgres}"; \
		if docker ps --format "{{.Names}}" | grep -q "^$$DB_CONTAINER$$"; then \
			echo "PostgreSQL already running: $$DB_CONTAINER"; \
		else \
			if docker ps -a --format "{{.Names}}" | grep -q "^$$DB_CONTAINER$$"; then \
				echo "Starting existing PostgreSQL container "$$DB_CONTAINER""; \
				docker start "$$DB_CONTAINER"; \
			else \
				echo "Container not found. Run: make db-setup"; \
				exit 1; \
			fi; \
		fi; \
	'

db-stop:
	@ENV_FILE="$(ENV_FILE)" bash -lc '\
		set -euo pipefail; \
		if [[ -f "$$ENV_FILE" ]]; then set -a; source "$$ENV_FILE"; set +a; fi; \
		DB_CONTAINER="$${DB_CONTAINER:-litellm-postgres}"; \
		if docker ps --format "{{.Names}}" | grep -q "^$$DB_CONTAINER$$"; then \
			echo "Stopping PostgreSQL: $$DB_CONTAINER"; \
			docker stop "$$DB_CONTAINER"; \
		else \
			echo "PostgreSQL not running"; \
		fi; \
	'

db-status:
	@ENV_FILE="$(ENV_FILE)" bash -lc '\
		set -euo pipefail; \
		if [[ -f "$$ENV_FILE" ]]; then set -a; source "$$ENV_FILE"; set +a; fi; \
		DB_CONTAINER="$${DB_CONTAINER:-litellm-postgres}"; \
		DB_PORT="$${DB_PORT:-54329}"; \
		DB_NAME="$${DB_NAME:-litellm}"; \
		if docker ps --format "{{.Names}}" | grep -q "^$$DB_CONTAINER$$"; then \
			echo "PostgreSQL running"; \
			echo "Container: $$DB_CONTAINER"; \
			echo "Host Port: $$DB_PORT"; \
			echo "DB: $$DB_NAME"; \
		else \
			echo "PostgreSQL not running"; \
			exit 1; \
		fi; \
	'

# Remove the container entirely
db-clean: db-stop
	@ENV_FILE="$(ENV_FILE)" bash -lc '\
		set -euo pipefail; \
		if [[ -f "$$ENV_FILE" ]]; then set -a; source "$$ENV_FILE"; set +a; fi; \
		DB_CONTAINER="$${DB_CONTAINER:-litellm-postgres}"; \
		echo "Removing PostgreSQL container "$$DB_CONTAINER""; \
		docker rm -f "$$DB_CONTAINER" 2>/dev/null || true; \
	'

ui:
	@open http://127.0.0.1:4000/ui

swagger:
	@open http://127.0.0.1:4000

##
# E2E Tests
##

# Run all e2e tests (vision, video, voice, reasoning, nonthinking, tools)
e2e-test:
	@ENV_FILE="$(ENV_FILE)" bash -lc '\
		set -euo pipefail; \
		if [[ -f "$$ENV_FILE" ]]; then set -a; source "$$ENV_FILE"; set +a; fi; \
		echo "Running all e2e tests..."; \
		uv run e2e_test.py all; \
	'

# Run voice-agent warm-cache test
e2e-voice:
	@ENV_FILE="$(ENV_FILE)" bash -lc '\
		set -euo pipefail; \
		if [[ -f "$$ENV_FILE" ]]; then set -a; source "$$ENV_FILE"; set +a; fi; \
		echo "Running voice-agent test..."; \
		uv run e2e_test.py voice; \
	'

# Run vision test with demo.png
e2e-image:
	@ENV_FILE="$(ENV_FILE)" bash -lc '\
		set -euo pipefail; \
		if [[ -f "$$ENV_FILE" ]]; then set -a; source "$$ENV_FILE"; set +a; fi; \
		echo "Running vision test with demo.png..."; \
		uv run e2e_test.py vision; \
	'

# Run video test with demo.mp4
e2e-video:
	@ENV_FILE="$(ENV_FILE)" bash -lc '\
		set -euo pipefail; \
		if [[ -f "$$ENV_FILE" ]]; then set -a; source "$$ENV_FILE"; set +a; fi; \
		echo "Running video test with demo.mp4..."; \
		uv run e2e_test.py video demo.mp4; \
	'

# Run audio transcription test with demo.wav
e2e-audio:
	@ENV_FILE="$(ENV_FILE)" bash -lc '\
		set -euo pipefail; \
		if [[ -f "$$ENV_FILE" ]]; then set -a; source "$$ENV_FILE"; set +a; fi; \
		echo "Running audio transcription test with demo.wav..."; \
		uv run e2e_test.py audio; \
	'

##
# Claude Code
##

# Install Claude Code CLI
setup-claude:
	@echo "Installing Claude Code CLI..."; \
	curl -fsSL https://claude.ai/install.sh | bash; \
	echo "Claude Code installed"

# Build custom Claude Code Docker image with preseeded ~/.claude config.
# Usage: make build-claude CLAUDE_DIR=path/to/.claude  (defaults to ~/.claude)
build-claude:
	@CLAUDE_DIR="$(CLAUDE_DIR)" bash -lc '\
		set -euo pipefail; \
		CLAUDE_DIR="$${CLAUDE_DIR:-$$HOME/.claude}"; \
		if [[ ! -d "$$CLAUDE_DIR" ]]; then echo "Claude config dir not found: $$CLAUDE_DIR"; exit 1; fi; \
		echo "Building custom Claude Code image from $$CLAUDE_DIR..."; \
		rm -rf .claude-home; \
		cp -R "$$CLAUDE_DIR" .claude-home; \
		docker build -f Dockerfile.claude -t claude-code-custom .; \
		rm -rf .claude-home; \
		echo "Built claude-code-custom image" \
	'

# Start Claude Code in Docker connected to LiteLLM proxy (usage: make claude [DIR])
# DIR can be passed positionally (make claude ./test-workspace) or as DIR= (make claude DIR=./test-workspace)
# If DIR is not given, defaults to WORKSPACE_DIR from .env
# Uses custom claude-code-custom image if it exists, otherwise falls back to official image.
claude:
	@bash scripts/claude.sh $(MAKEOVERRIDES)

##
# Hermes
##

# Install Hermes CLI, Python bot deps, and run health check
setup-hermes:
	@echo "Installing Hermes..."; \
	curl -fsSL https://hermes-agent.nousresearch.com/install.sh | bash; \
	echo "Sourcing shell config..."; \
	source "$$HOME/.zshrc" 2>/dev/null || true; \
	echo "Installing Python bot dependencies into Hermes agent..."; \
	HERMES_AGENT="$$HOME/.hermes/hermes-agent"; \
	if [[ -d "$$HERMES_AGENT" ]]; then \
		cd "$$HERMES_AGENT" && $$HOME/.hermes/bin/uv add python-telegram-bot discord.py; \
	else \
		echo "Warning: Hermes agent dir not found at $$HERMES_AGENT — skipping bot deps"; \
	fi; \
	echo "Running hermes doctor --fix..."; \
	hermes doctor --fix; \
	echo "Hermes installed successfully"

# Generate ~/.hermes/config.yaml from .env using Jinja2 template
generate-hermes-config:
	@ENV_FILE="$(ENV_FILE)" bash -lc '\
		set -euo pipefail; \
		if [[ -f "$$ENV_FILE" ]]; then set -a; source "$$ENV_FILE"; set +a; fi; \
		echo "Generating Hermes config from .env..."; \
		uv run scripts/generate_hermes_config.py; \
	'

# Convenience: install Hermes + generate config
setup-hermes-full: setup-hermes generate-hermes-config
	@echo "Hermes is ready. Proxy at http://127.0.0.1:4000/v1"

# Start Hermes chat connected to LiteLLM proxy
hermes:
	@ENV_FILE="$(ENV_FILE)" bash -lc '\
		set -euo pipefail; \
		if [[ -f "$$ENV_FILE" ]]; then set -a; source "$$ENV_FILE"; set +a; fi; \
		MODEL="$${LLM_MODEL:-Qwen3.6-27B-FP8}"; \
		echo "Starting Hermes chat with model $$MODEL..."; \
		hermes chat --provider custom --model "$$MODEL"; \
	'

# List Hermes containers with label hermes-agent=1
hermes-containers:
	@docker ps -a \
		--filter label=hermes-agent=1 \
		--format 'table {{.ID}}\t{{.Names}}\t{{.Status}}\t{{.Image}}'