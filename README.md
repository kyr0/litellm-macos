# LiteLLM Local Proxy for macOS

> With Claude Code + Hermes Integration

Local [LiteLLM](https://github.com/BerriAI/litellm) proxy deployment for macOS, providing an OpenAI-compatible API endpoint for local LLM inference with full multimodal support and super-simple `Makefile`-based setup and management.

## Features

- **OpenAI-Compatible API** — Drop-in replacement for `api.openai.com` with `/v1/chat/completions`, `/v1/models`, `/v1/audio/transcriptions`, and more
- **Vision** — Image understanding via base64-encoded images (PNG, JPEG, WebP, GIF)
- **Video** — Video understanding via base64-encoded MP4 files
- **Voice Agent** — Warm-prefix-cache streaming with TTFT and throughput metrics
- **Audio Transcription** — Whisper-powered speech-to-text with RTF metrics
- **Tool Calling** — Multi-turn function-calling with built-in calculator, terminal, and Python tools
- **Reasoning Mode** — Thinking/reasoning output with step-by-step analysis
- **Database-Backed** — PostgreSQL persistence via Docker with Prisma ORM migrations
- **Makefile Management** — One-command start/stop/status/health for server and database

## Prerequisites

- **macOS** with [Homebrew](https://brew.sh/)
- **Docker** — for PostgreSQL container
- **uv** — Python package manager (`brew install uv`)
- **LiteLLM** — installed via uv (`uv tool install litellm`)

## Installation

```bash
# 1. Clone or download this repo
git clone <repo-url> && cd litellm-macos

# 2. Install LiteLLM
uv tool install litellm

# 3. Configure environment
cp .env.example .env  # if available, otherwise edit .env directly
```

Edit `.env` with your settings:

| Variable | Description | Default |
|---|---|---|
| `LLM_MODEL` | Model name (for `model_name`) | `Qwen3.6-27B-FP8` |
| `LLM_MODEL_FULL` | Full model ID (for `model`) | `openai/Qwen3.6-27B-FP8` |
| `LLM_BASEURL` | Backend LLM API URL | `http://localhost:11434/v1` |
| `LLM_APIKEY` | Backend API key | `my-local-dev-key` |
| `LITELLM_MASTER_KEY` | Proxy master key | `my-local-dev-key` |
| `HOST` | Bind address | `127.0.0.1` |
| `PORT` | Bind port | `4000` |
| `DB_NAME` | Database name | `litellm` |
| `DB_USER` | Database user | `litellm` |
| `DB_PASSWORD` | Database password | `litellm` |
| `DB_PORT` | Database host port | `54329` |
| `DATABASE_URL` | Full connection string | `postgresql://litellm:litellm@127.0.0.1:54329/litellm` |

Edit [`config.yaml`](config.yaml) to configure model routing:

```yaml
model_list:
  - model_name: os.environ/LLM_MODEL
    litellm_params:
      model: os.environ/LLM_MODEL_FULL
      api_base: os.environ/LLM_BASEURL
      api_key: os.environ/LLM_APIKEY

general_settings:
  master_key: os.environ/LITELLM_MASTER_KEY
  database_url: os.environ/DATABASE_URL
```

## Quick Start

```bash
# Setup database (installs libpq, creates container, runs migrations)
make db-setup

# Start the proxy server
make start

# Check health
make health
```

## Makefile Targets

### Server

| Command | Description |
|---|---|
| `make start` | Start LiteLLM proxy |
| `make stop` | Stop LiteLLM proxy |
| `make restart` | Restart LiteLLM proxy |
| `make status` | Show server PID and URL |
| `make health` | Check liveliness and readiness endpoints |
| `make test` | Send a quick chat completion test |
| `make models` | List available models |
| `make logs` | Tail server logs |
| `make clean` | Remove `.run/` and `logs/` |
| `make ui` | Open LiteLLM UI in browser |
| `make swagger` | Open API docs in browser |

### Database

| Command | Description |
|---|---|
| `make db-setup` | Full setup: libpq + container + Prisma + migrations |
| `make db-start` | Start PostgreSQL container |
| `make db-stop` | Stop PostgreSQL container |
| `make db-status` | Show container status |
| `make db-migrate` | Run Prisma migrations (`prisma db push`) |
| `make db-clean` | Stop and remove container |

### E2E Tests

| Command | Description |
|---|---|
| `make e2e-test` | Run all tests (vision, video, voice, audio, reasoning, nonthinking, tools) |
| `make e2e-voice` | Voice-agent warm-cache test |
| `make e2e-image` | Vision test with `demo.png` |
| `make e2e-video` | Video test with `demo.mp4` |
| `make e2e-audio` | Audio transcription test with `demo.wav` |

### Hermes

| Command | Description |
|---|---|
| `make setup-hermes` | Install Hermes CLI and run `hermes doctor` |
| `make generate-hermes-config` | Generate `~/.hermes/config.yaml` from `.env` |
| `make hermes-setup` | Install Hermes + generate config in one step |
| `make hermes` | Start Hermes chat connected to LiteLLM proxy |

### Claude Code

| Command | Description |
|---|---|
| `make setup-claude` | Install Claude Code CLI |
| `make build-claude` | Build custom Claude Code Docker image with preseeded config |
| `make build-claude CLAUDE_DIR=./test-workspace/.claude` | Build using a custom `.claude` dir (default: `~/.claude`) |
| `make claude` | Start Claude Code connected to LiteLLM proxy |

## Use with Hermes

Install Hermes and generate its config from your `.env` in a single command:

```bash
# Choose: "Full setup (install + config)" -> "Custom endpoint (enter URL manually)" -> API base URL: "http://127.0.0.1:4000/v1" -> API key: "my-local-dev-key" (or from .env) -> Select API compatibility mode: 2 or ENTER (2. Chat Completions) -> prints Detected model: $model -> Use this model? Y -> Context length in tokens: Leave blank -> Display name: "LiteLLM" -> Save config -> Backend: Docker (keep current) -> Set-up Messaging as you need it
make hermes-setup

# Or just regenerate config after changing .env
make generate-hermes-config

# Start a chat session
make hermes
```

Hermes will connect to your local LiteLLM proxy using the model, host, port, and API key from `.env`.

## Use with Claude Code

Connect Claude Code to your local LiteLLM proxy via the Anthropic-compatible gateway:

```bash
# Install Claude Code
make setup-claude

# (Optional) Build custom Docker image with preseeded ~/.claude config and skills.
# This shares your local .claude directory (skills, settings) into the container
# and applies safe per-field Python merges for settings.json and .claude.json.
make build-claude  # uses ~/.claude by default
make build-claude CLAUDE_DIR=./test-workspace/.claude  # use a different .claude dir

# Start Claude Code (uses LLM_MODEL, HOST, PORT, LITELLM_MASTER_KEY from .env)
# Automatically uses custom image if built, otherwise falls back to official image.
make claude
make claude ./test-workspace  # specify custom workspace directory
make claude DIR=./test-workspace  # or use DIR= syntax
```

## Firecrawl

Firecrawl allows for searching/scraping the web.
It can be deployed locally via Docker and configured to use the LiteLLM proxy as its LLM backend; usually serves on: `http://localhost:3002`

## Project Structure

```
├── .env                  # Environment variables
├── config.yaml           # LiteLLM proxy configuration
├── Makefile              # Server, database, and test targets
├── e2e_test.py           # Comprehensive e2e test suite
├── demo.png              # Sample image for vision tests
├── demo.mp4              # Sample video for video tests
├── demo.wav              # Sample audio for transcription tests
└── README.md
```

## API Usage

```bash
# Chat completion
curl http://127.0.0.1:4000/v1/chat/completions \
  -H "Authorization: Bearer local-dev-key" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "Qwen3.6-27B-FP8",
    "messages": [{"role": "user", "content": "Hello!"}],
    "max_tokens": 128
  }'

# List models
curl http://127.0.0.1:4000/v1/models \
  -H "Authorization: Bearer local-dev-key"
```

## License

MIT
