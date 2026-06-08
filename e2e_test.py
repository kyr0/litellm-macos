# /// script
# requires-python = ">=3.10"
# dependencies = ["openai"]
# ///
"""Qwen3.6 smoke test - vision + video + tool-calling via OpenAI-compatible API.

Usage:
    OPENAI_BASE_URL=http://localhost:4000/v1 OPENAI_API_KEY=local-dev-key uv run smoke_test.py [vision|video|tools|reasoning|nonthinking|all]
    OPENAI_BASE_URL=http://localhost:4000/v1 OPENAI_API_KEY=local-dev-key uv run smoke_test.py video demo.mp4
Environment (loaded from .env, or set manually):
    OPENAI_BASE_URL   e.g. http://localhost:4000/v1
    OPENAI_API_KEY    e.g. local-dev-key
"""

import base64
import json
import os
import random
import subprocess
import sys
import time
from pathlib import Path

from openai import OpenAI


VOICE_SYSTEM_PROMPT = (
    "You are a concise voice assistant. Keep answers under 3 sentences. "
    "Respond naturally and directly."
)


def _load_dotenv(path: Path = Path(__file__).parent / ".env") -> None:
    """Minimal .env loader - no external deps."""
    if not path.is_file():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, _, val = line.partition("=")
        key, val = key.strip(), val.strip()
        if key:
            os.environ.setdefault(key, val)

_load_dotenv()

# ---------------------------------------------------------------------------
# Tool implementations
# ---------------------------------------------------------------------------

def add_number(a: str, b: str) -> float:
    return float(a) + float(b)

def multiply_number(a: str, b: str) -> float:
    return float(a) * float(b)

def substract_number(a: str, b: str) -> float:
    return float(a) - float(b)

def write_a_story() -> str:
    return random.choice([
        "A long time ago in a galaxy far far away...",
        "There were 2 friends who loved sloths and code...",
        "The world was ending because every sloth evolved to have superhuman intelligence...",
        "Unbeknownst to one friend, the other accidentally coded a program to evolve sloths...",
    ])

def terminal(command: str) -> str:
    blocked = ["rm", "sudo", "dd", "chmod"]
    if any(kw in command for kw in blocked):
        msg = f"Cannot execute commands containing {blocked} since they are dangerous"
        print(msg)
        return msg
    print(f"Executing terminal command `{command}`")
    try:
        result = subprocess.run(
            command, capture_output=True, text=True, shell=True, check=True,
        )
        return result.stdout
    except subprocess.CalledProcessError as e:
        return f"Command failed: {e.stderr}"

def python_exec(code: str) -> str:
    data: dict = {}
    exec(code, data)  # noqa: S102 - local smoke test only
    data.pop("__builtins__", None)
    return str(data)

MAP_FN = {
    "add_number": add_number,
    "multiply_number": multiply_number,
    "substract_number": substract_number,
    "write_a_story": write_a_story,
    "terminal": terminal,
    "python": python_exec,
}

# ---------------------------------------------------------------------------
# Tool schemas (OpenAI function-calling format)
# ---------------------------------------------------------------------------

tools = [
    {
        "type": "function",
        "function": {
            "name": "add_number",
            "description": "Add two numbers.",
            "parameters": {
                "type": "object",
                "properties": {
                    "a": {"type": "string", "description": "The first number."},
                    "b": {"type": "string", "description": "The second number."},
                },
                "required": ["a", "b"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "multiply_number",
            "description": "Multiply two numbers.",
            "parameters": {
                "type": "object",
                "properties": {
                    "a": {"type": "string", "description": "The first number."},
                    "b": {"type": "string", "description": "The second number."},
                },
                "required": ["a", "b"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "substract_number",
            "description": "Substract two numbers.",
            "parameters": {
                "type": "object",
                "properties": {
                    "a": {"type": "string", "description": "The first number."},
                    "b": {"type": "string", "description": "The second number."},
                },
                "required": ["a", "b"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_a_story",
            "description": "Writes a random story.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "terminal",
            "description": "Perform operations from the terminal.",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {
                        "type": "string",
                        "description": "The command you wish to launch, e.g. `ls`, `echo hello`, ...",
                    },
                },
                "required": ["command"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "python",
            "description": "Call a Python interpreter with some Python code that will be ran.",
            "parameters": {
                "type": "object",
                "properties": {
                    "code": {"type": "string", "description": "The Python code to run"},
                },
                "required": ["code"],
            },
        },
    },
]

# ---------------------------------------------------------------------------
# Test helpers
# ---------------------------------------------------------------------------

def get_client() -> tuple[OpenAI, str]:
    """Create OpenAI client and discover the served model name."""
    # Prefer local keys from .env over system-level OPENAI_API_KEY (e.g. OpenAI CLI)
    local_key = os.environ.get("LITELLM_MASTER_KEY") or os.environ.get("API_KEY") or "local-dev-key"
    os.environ["OPENAI_API_KEY"] = local_key

    # Ensure base URL ends with /v1 so the SDK resolves /v1/models, /v1/chat/completions, etc.
    base_url = os.environ.get("OPENAI_BASE_URL", "")
    if not base_url:
        # Fallback: construct from HOST/PORT in .env
        host = os.environ.get("HOST", "127.0.0.1")
        port = os.environ.get("PORT", "4000")
        base_url = f"http://{host}:{port}"
    if not base_url.rstrip("/").endswith("/v1"):
        os.environ["OPENAI_BASE_URL"] = base_url.rstrip("/") + "/v1"

    client = OpenAI()  # reads OPENAI_BASE_URL & OPENAI_API_KEY from env
    models = client.models.list()
    model_list = list(models)
    if not model_list:
        raise RuntimeError("No models available from the server")
    # Prefer a non-embedding model (embedding models don't support chat)
    chat_model = next(
        (m for m in model_list if "embed" not in m.id.lower()),
        model_list[0],
    )
    model_name = chat_model.id
    print(f"Using model = {model_name}")
    return client, model_name


def _extract_content(message) -> tuple[str | None, str | None]:
    """Extract (content, reasoning) from a chat completion message.

    With --reasoning-parser, the model's thinking goes into the 'reasoning'
    field and the final answer into 'content'.  When thinking is disabled
    the model may still route everything through reasoning, so we handle both.
    """
    content = message.content
    raw = message.model_extra or {}
    reasoning = raw.get("reasoning") or raw.get("reasoning_content")
    return content, reasoning


def load_image_as_data_url(path: str) -> str:
    """Read a local image and return a base64 data URL."""
    img_path = Path(path)
    if not img_path.exists():
        raise FileNotFoundError(f"Image not found: {img_path}")
    data = img_path.read_bytes()
    suffix = img_path.suffix.lower().lstrip(".")
    mime = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "gif": "image/gif", "webp": "image/webp"}.get(suffix, "image/png")
    b64 = base64.b64encode(data).decode()
    return f"data:{mime};base64,{b64}"


class _StreamResult:
    """Holds a streamed response + timing metrics with dict-like access."""
    def __init__(self, response, ttft_ms: float, total_ms: float):
        self.response = response
        self.ttft = ttft_ms
        self.total = total_ms
        self.usage = response.usage
    def __getitem__(self, key: str):
        return getattr(self, key)


def _stream_and_measure(client: OpenAI, model_name: str, messages: list) -> _StreamResult:
    """Stream a chat completion and measure TTFT + total time."""
    start = time.monotonic()
    first_token_time = None
    full_text = ""
    stream = client.chat.completions.create(
        model=model_name,
        messages=messages,
        stream=True,
    )
    for chunk in stream:
        if chunk.choices[0].delta.content:
            if first_token_time is None:
                first_token_time = time.monotonic()
            full_text += chunk.choices[0].delta.content
            print(chunk.choices[0].delta.content, end="", flush=True)
    elapsed = time.monotonic() - start
    ttft_ms = (first_token_time - start) * 1000 if first_token_time else 0
    total_ms = elapsed * 1000
    print(f"\n[TTFT: {ttft_ms:.0f}ms | Total: {total_ms:.0f}ms]")
    # Build a mock response with usage for metrics
    usage = type("Usage", (), {
        "prompt_tokens": 0,
        "completion_tokens": len(full_text.split()),
        "total_tokens": len(full_text.split()),
    })()
    resp = type("Response", (), {"usage": usage})()
    return _StreamResult(resp, ttft_ms, total_ms)


def _print_metrics(response, elapsed_s: float | None = None, label: str = "") -> None:
    """Print token usage, elapsed time, throughput, and RTF.

    Accepts either a regular response + elapsed_s, or a _StreamResult
    (which carries its own timing data).
    """
    if isinstance(response, _StreamResult):
        elapsed_s = response.total / 1000
        response = response.response
    usage = response.usage
    prompt_tokens = usage.prompt_tokens if usage else 0
    completion_tokens = usage.completion_tokens if usage else 0
    total_tokens = usage.total_tokens if usage else 0

    # Throughput (tokens/sec of generated output)
    throughput = completion_tokens / elapsed_s if elapsed_s > 0 else 0.0

    # RTF (Real Time Factor) = wall_time / generation_time_equivalent
    # For video: use video duration concept; for text we approximate with output tokens / typical speech rate
    # A common definition: RTF = elapsed_seconds / (output_tokens / 15) where 15 tok/s ~ 1x real-time for speech
    # For general inference, RTF = elapsed / (output_tokens / 50) where 50 tok/s is "real-time" equivalent
    rtf = elapsed_s / (completion_tokens / 50) if completion_tokens > 0 else float("inf")

    extra = f" ({label})" if label else ""
    print(f"\n--- Metrics{extra} ---")
    print(f"  Prompt tokens:    {prompt_tokens}")
    print(f"  Output tokens:    {completion_tokens}")
    print(f"  Total tokens:     {total_tokens}")
    print(f"  Elapsed time:     {elapsed_s:.2f}s")
    print(f"  Throughput:       {throughput:.1f} tok/s")
    print(f"  RTF (x50 ref):    {rtf:.2f}")


def _get_audio_duration(path: Path) -> float:
    """Get audio duration in seconds from file metadata (stdlib only)."""
    import wave
    suffix = path.suffix.lower()
    if suffix == ".wav":
        with wave.open(str(path), "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate()
            return frames / rate if rate > 0 else 0.0
    return 0.0


def smoke_test_vision(client: OpenAI, model_name: str) -> None:
    """Send a vision request with a local qwen.png image (base64-encoded)."""
    print("\n" + "=" * 60)
    print("VISION TEST")
    print("=" * 60)

    # Load local demo.png (next to this script)
    script_dir = Path(__file__).resolve().parent
    image_url = load_image_as_data_url(str(script_dir / "demo.png"))
    print(f"Loaded demo.png ({len(image_url)} chars base64)")

    messages = [
        {
            "role": "user",
            "content": [
                {
                    "type": "image_url",
                    "image_url": {"url": image_url},
                },
                {"type": "text", "text": "What do you see in this image? Describe it briefly."},
            ],
        }
    ]

    start = time.monotonic()
    response = client.chat.completions.create(
        model=model_name,
        messages=messages,
        max_tokens=32768,
        temperature=0.7,
        top_p=0.8,
        presence_penalty=1.5,
        extra_body={
            "top_k": 20,
            "chat_template_kwargs": {"enable_thinking": False},
        },
    )
    elapsed = time.monotonic() - start
    content, reasoning = _extract_content(response.choices[0].message)
    print(f"Response: {content or reasoning}")
    _print_metrics(response, elapsed, "vision")


def smoke_test_audio(client: OpenAI, audio_path: str | None = None) -> None:
    """Transcribe a local audio file using the /v1/audio/transcriptions endpoint."""
    print("\n" + "=" * 60)
    print("AUDIO TRANSCRIPTION TEST")
    print("=" * 60)

    script_dir = Path(__file__).resolve().parent
    if audio_path is None:
        audio_path = str(script_dir / "demo.wav")
    audio_file = Path(audio_path)
    if not audio_file.exists():
        print(f"Audio file not found: {audio_file}")
        return
    print(f"Transcribing {audio_file.name} ({audio_file.stat().st_size} bytes)")

    # Get audio duration from file metadata (Whisper response may not expose it)
    audio_duration = _get_audio_duration(audio_file)

    start = time.monotonic()
    try:
        with audio_file.open("rb") as f:
            response = client.audio.transcriptions.create(
                model="whisper-1",
                file=f,
            )
    except Exception as e:  # noqa: BLE001
        print(f"Skipped — transcription not available: {e}")
        return
    elapsed = time.monotonic() - start
    print(f"Transcription: {response.text}")
    # RTF for transcription = wall_time / audio_duration (lower is faster)
    rtf = elapsed / audio_duration if audio_duration > 0 else float("inf")
    print(f"\n--- Metrics (audio) ---")
    print(f"  Elapsed time:     {elapsed:.2f}s")
    print(f"  Audio duration:   {audio_duration:.2f}s")
    print(f"  RTF:              {rtf:.2f}")


def smoke_test_stream(client: OpenAI, model_name: str) -> None:
    """Stream a short response and measure TTFT + throughput."""
    print("\n" + "=" * 60)
    print("STREAMING TEST (cold)")
    print("=" * 60)

    messages = [
        {"role": "system", "content": VOICE_SYSTEM_PROMPT},
        {"role": "user", "content": "What causes thunder?"},
    ]

    m = _stream_and_measure(client, model_name, messages)
    print()
    _print_metrics(m)


def smoke_test_voice(client: OpenAI, model_name: str, n_rounds: int = 5) -> None:
    """Simulate voice-agent turns with warm prefix caches.

    Uses the same system prompt so the server's prefix cache is hot.
    Measures per-turn TTFT and total round-trip time.
    """
    print("\n" + "=" * 60)
    print("VOICE-AGENT WARM-CACHE TEST")
    print("=" * 60)

    user_turns = [
        "What's the weather like today?",
        "Set a timer for five minutes.",
        "Tell me a fun fact.",
        "How far is the moon?",
        "What time is it in Tokyo?",
        "Remind me to call mom at six.",
        "What's 15 percent of 80?",
        "Play some jazz music.",
        "Who invented the telephone?",
        "Translate 'good morning' to French.",
        "What's the capital of Peru?",
        "How many ounces in a gallon?",
    ]
    random.shuffle(user_turns)
    user_turns = user_turns[:n_rounds]

    # Append a unique nonce so the user portion is never a full cache hit -
    # only the system-prompt prefix cache is exercised.
    nonce = int(time.time() * 1000)
    user_turns = [f"{t} [{nonce + i}]" for i, t in enumerate(user_turns)]

    ttfts = []
    totals = []

    for i, utterance in enumerate(user_turns, 1):
        print(f"\n--- Turn {i}: \"{utterance}\" ---")
        messages = [
            {"role": "system", "content": VOICE_SYSTEM_PROMPT},
            {"role": "user", "content": utterance},
        ]
        m = _stream_and_measure(client, model_name, messages)
        _print_metrics(m)
        ttfts.append(m["ttft"])
        totals.append(m["total"])

    print("\n" + "-" * 60)
    print("VOICE-AGENT SUMMARY (warm cache)")
    print("-" * 60)
    print(f"  Turns:      {len(ttfts)}")
    print(f"  Avg TTFT:   {sum(ttfts)/len(ttfts):.0f} ms")
    print(f"  Min TTFT:   {min(ttfts):.0f} ms")
    print(f"  Max TTFT:   {max(ttfts):.0f} ms")
    print(f"  Avg total:  {sum(totals)/len(totals):.0f} ms")
    print(f"  Min total:  {min(totals):.0f} ms")
    print(f"  Max total:  {max(totals):.0f} ms")
    # RTF for voice: avg total time per turn in seconds (lower = faster)
    avg_total_s = sum(totals) / len(totals) / 1000
    print(f"  Avg RTF:      {avg_total_s:.3f}s/turn")


def _load_video_as_data_url(path: str) -> str:
    """Read a local video and return a base64 data URL."""
    video_path = Path(path)
    if not video_path.exists():
        raise FileNotFoundError(f"Video not found: {video_path}")
    data = video_path.read_bytes()
    b64 = base64.b64encode(data).decode()
    return f"data:video/mp4;base64,{b64}"


def smoke_test_video(client: OpenAI, model_name: str, video_path: str | None = None) -> None:
    """Send a video inference request using base64 data URL."""
    print("\n" + "=" * 60)
    print("VIDEO TEST")
    print("=" * 60)

    # Default: look for demo.mp4 next to this script, or allow override
    script_dir = Path(__file__).resolve().parent
    if video_path is None:
        video_path = str(script_dir / "demo.mp4")

    src = Path(video_path).resolve()
    if not src.exists():
        print(f"Video not found: {src}")
        return

    video_url = _load_video_as_data_url(str(src))
    print(f"Loaded {src.name} ({len(video_url)} chars base64)")

    messages = [
        {
            "role": "user",
            "content": [
                {
                    "type": "video_url",
                    "video_url": {"url": video_url},
                },
                {"type": "text", "text": "Describe the video briefly."},
            ],
        }
    ]

    start = time.monotonic()
    response = client.chat.completions.create(
        model=model_name,
        messages=messages,
        max_tokens=8192,
        temperature=0.01,
        top_p=0.1,
        extra_body={
            "top_k": 1,
            "chat_template_kwargs": {
                "add_generation_prompt": True,
                "tokenize": False,
                "enable_thinking": False,
            },
            "mm_processor_kwargs": {
                "use_audio_in_video": False,
                "return_audio": False,
                "video_num_frames": 24,
                "fps": 8,
            },
        },
    )
    elapsed = time.monotonic() - start

    content, reasoning = _extract_content(response.choices[0].message)
    print(f"Response: {content or reasoning}")
    _print_metrics(response, elapsed, "video")


def smoke_test_reasoning(client: OpenAI, model_name: str) -> None:
    """Test thinking (reasoning) mode with a math/logic problem."""
    print("\n" + "=" * 60)
    print("REASONING (THINKING) TEST")
    print("=" * 60)

    messages = [
        {
            "role": "user",
            "content": "How many r's are in the word 'strawberry'? Think step by step.",
        }
    ]

    start = time.monotonic()
    # Thinking mode params
    response = client.chat.completions.create(
        model=model_name,
        messages=messages,
        max_tokens=32768,
        temperature=1.0,
        top_p=0.95,
        presence_penalty=1.5,
        extra_body={
            "top_k": 20,
            "chat_template_kwargs": {"enable_thinking": True},
        },
    )
    elapsed = time.monotonic() - start
    content, reasoning = _extract_content(response.choices[0].message)
    if reasoning:
        # Show a truncated version of the thinking
        preview = reasoning[:500] + ("..." if len(reasoning) > 500 else "")
        print(f"Thinking ({len(reasoning)} chars): {preview}")
    print(f"Answer: {content or '(empty - check reasoning above)'}")
    _print_metrics(response, elapsed, "reasoning")


def smoke_test_nonthinking(client: OpenAI, model_name: str) -> None:
    """Test instruct (non-thinking) mode."""
    print("\n" + "=" * 60)
    print("NON-THINKING (INSTRUCT) TEST")
    print("=" * 60)

    messages = [
        {
            "role": "user",
            "content": "Explain in 2-3 sentences what a MoE (Mixture of Experts) model is.",
        }
    ]

    start = time.monotonic()
    # Non-thinking mode params
    response = client.chat.completions.create(
        model=model_name,
        messages=messages,
        max_tokens=512,
        temperature=0.7,
        top_p=0.8,
        presence_penalty=1.5,
        extra_body={
            "top_k": 20,
            "chat_template_kwargs": {"enable_thinking": False},
        },
    )
    elapsed = time.monotonic() - start
    content, reasoning = _extract_content(response.choices[0].message)
    print(f"Response: {content or reasoning}")
    _print_metrics(response, elapsed, "nonthinking")


def smoke_test_tools(
    client: OpenAI,
    model_name: str,
    temperature: float = 0.6,
    top_p: float = 0.95,
    top_k: int = 20,
    min_p: float = 0.0,
    repetition_penalty: float = 1.0,
) -> None:
    """Run a multi-turn tool-calling loop."""
    print("\n" + "=" * 60)
    print("TOOL-CALLING TEST")
    print("=" * 60)

    messages = [
        {
            "role": "user",
            "content": "What is (12 + 8) * 3? Use the calculator tools to compute step by step.",
        }
    ]

    has_tool_calls = True
    round_num = 0
    while has_tool_calls:
        round_num += 1
        print(f"\n--- Round {round_num} ---")
        print(f"Messages ({len(messages)}): {json.dumps(messages[-1], indent=2, default=str)}")

        round_start = time.monotonic()
        response = client.chat.completions.create(
            model=model_name,
            messages=messages,
            temperature=temperature,
            top_p=top_p,
            tools=tools,
            tool_choice="auto",
            extra_body={
                "top_k": top_k,
                "min_p": min_p,
                "repetition_penalty": repetition_penalty,
            },
        )

        choice = response.choices[0].message
        tool_calls = choice.tool_calls or []
        content = choice.content or ""

        tool_calls_dict = [tc.to_dict() for tc in tool_calls] if tool_calls else []
        messages.append({
            "role": "assistant",
            "tool_calls": tool_calls_dict,
            "content": content,
        })

        if content:
            print(f"Assistant: {content}")

        if not tool_calls:
            has_tool_calls = False
        else:
            for tc in tool_calls:
                fx = tc.function.name
                args = json.loads(tc.function.arguments)
                print(f"  Tool call: {fx}({args})")
                out = MAP_FN[fx](**args)
                print(f"  Result: {out}")
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "name": fx,
                    "content": str(out),
                })

        round_elapsed = time.monotonic() - round_start
        _print_metrics(response, round_elapsed, f"tools_round_{round_num}")

    print("\nFinal answer:", messages[-1].get("content", "(no content)"))


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    mode = sys.argv[1] if len(sys.argv) > 1 else "all"
    video_file = sys.argv[2] if len(sys.argv) > 2 else None
    client, model_name = get_client()

    if mode in ("vision", "all"):
        smoke_test_vision(client, model_name)
    if mode == "video":
        smoke_test_video(client, model_name, video_file)
    elif mode == "all":
        smoke_test_video(client, model_name)
    if mode in ("voice", "all"):
        smoke_test_voice(client, model_name)
    if mode in ("audio", "all"):
        smoke_test_audio(client)
    if mode in ("reasoning", "all"):
        smoke_test_reasoning(client, model_name)
    if mode in ("nonthinking", "all"):
        smoke_test_nonthinking(client, model_name)
    if mode in ("tools", "all"):
        smoke_test_tools(client, model_name)

    print("\nSmoke test complete!")


if __name__ == "__main__":
    main()
