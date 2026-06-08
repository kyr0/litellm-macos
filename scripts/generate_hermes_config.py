"""Generate ~/.hermes/config.yaml from .env using a Jinja2 template.

Reads environment variables from the project .env file, resolves relative
paths to absolute, renders the Hermes config template, and writes the
result to ~/.hermes/config.yaml.
"""

import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from jinja2 import Environment, FileSystemLoader

# Default max output tokens — safe value well under the full context window.
DEFAULT_MAX_TOKENS = 65536


def main() -> None:
    # Resolve paths relative to the repo root (parent of scripts/)
    repo_root = Path(__file__).resolve().parent.parent
    env_file = repo_root / ".env"
    templates_dir = repo_root / "templates"

    # Load .env into os.environ (does not override already-set vars)
    if env_file.exists():
        load_dotenv(env_file)
        print(f"Loaded .env from {env_file}")
    else:
        print(f"Warning: .env not found at {env_file}, using current environment", file=sys.stderr)

    # Resolve WORKSPACE_DIR: relative path from .env -> absolute path on disk
    workspace_rel = os.environ.get("WORKSPACE_DIR", "./workspace")
    workspace_path = (repo_root / workspace_rel).resolve()
    workspace_path.mkdir(parents=True, exist_ok=True)

    # Gather template variables from environment
    context = {
        "LLM_MODEL": os.environ.get("LLM_MODEL", "Qwen3.6-27B-FP8"),
        "HOST": os.environ.get("HOST", "127.0.0.1"),
        "PORT": os.environ.get("PORT", "4000"),
        "LLM_APIKEY": os.environ.get("LLM_APIKEY", "local-dev-key"),
        "LLM_MAX_CONTEXT": os.environ.get("LLM_MAX_CONTEXT", "262144"),
        "max_tokens": os.environ.get("LLM_MAX_TOKENS", str(DEFAULT_MAX_TOKENS)),
        "workspace_absolute": str(workspace_path),
    }

    # Render template
    env = Environment(
        loader=FileSystemLoader(str(templates_dir)),
        keep_trailing_newline=True,
    )
    template = env.get_template("hermes_config.yaml.j2")
    rendered = template.render(**context)

    # Write to ~/.hermes/config.yaml
    hermes_dir = Path.home() / ".hermes"
    hermes_dir.mkdir(parents=True, exist_ok=True)
    output_path = hermes_dir / "config.yaml"
    output_path.write_text(rendered)

    print(f"Generated Hermes config -> {output_path}")
    print(f"  model            = {context['LLM_MODEL']}")
    print(f"  base_url         = http://{context['HOST']}:{context['PORT']}/v1")
    print(f"  context          = {context['LLM_MAX_CONTEXT']}")
    print(f"  max_tokens       = {context['max_tokens']}")
    print(f"  workspace (abs)  = {context['workspace_absolute']}")


if __name__ == "__main__":
    main()
