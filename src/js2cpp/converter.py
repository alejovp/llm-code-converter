"""Prompting, streaming and code extraction for JS -> C++ conversion."""

from __future__ import annotations

import re
from collections.abc import Iterator

from .limits import MAX_REPLY_TOKENS
from .providers import get_provider

CPP_STANDARDS = ("c++17", "c++20", "c++23")

SYSTEM_PROMPT = """\
You are an expert software engineer who translates JavaScript into idiomatic, \
modern {std} that compiles and behaves identically.

Rules:
- Output ONLY one fenced code block tagged ```cpp containing a complete, \
self-contained translation unit. No explanations before or after it.
- Use only the C++ standard library. Include every header you use.
- Preserve observable behaviour exactly: the program must print the same \
stdout, byte for byte, as `node` running the original. Pay attention to how \
JavaScript formats numbers (e.g. 3 not 3.0, 0.1+0.2 -> 0.30000000000000004), \
booleans, arrays and objects when they are printed.
- If the JavaScript has top-level statements, put them in `int main()`. If it \
only defines functions/classes, translate them and add a small `main` that \
exercises them.
- Map JS types sensibly: number -> double (or an integer type when clearly \
integral), string -> std::string, arrays -> std::vector, objects/Map -> \
struct or std::unordered_map/std::map, closures -> lambdas, \
classes -> classes. Use RAII and smart pointers; never leak memory.
- Translate async/Promise code into synchronous equivalents unless real \
concurrency is required, in which case use std::thread / std::async.
- Keep the original function and variable names where possible and keep \
short comments where the translation is non-obvious.
"""

USER_PROMPT = """\
Convert this JavaScript to {std}:

```javascript
{code}
```
{extra}"""


def build_messages(js_code: str, std: str = "c++20", extra_instructions: str = "") -> list[dict]:
    if std not in CPP_STANDARDS:
        raise ValueError(f"Unsupported C++ standard: {std}")
    extra = (
        f"\nAdditional instructions:\n{extra_instructions.strip()}\n"
        if extra_instructions.strip()
        else ""
    )
    return [
        {"role": "system", "content": SYSTEM_PROMPT.format(std=std.upper())},
        {
            "role": "user",
            "content": USER_PROMPT.format(std=std.upper(), code=js_code.strip(), extra=extra),
        },
    ]


_THINK_RE = re.compile(r"<think>.*?(</think>|$)", re.DOTALL | re.IGNORECASE)
_FENCE_RE = re.compile(
    r"```[ \t]*(cpp|c\+\+|cxx|cc|hpp|h|c)?[ \t]*\n(.*?)(```|$)", re.DOTALL | re.IGNORECASE
)


def extract_code(text: str) -> str:
    """Pull the C++ out of a (possibly partial, still streaming) model reply.

    Handles reasoning models' <think> blocks, prefers a block tagged cpp, and
    tolerates an unterminated fence so streamed output shows up live.
    """
    text = _THINK_RE.sub("", text)
    blocks = _FENCE_RE.findall(text)
    if blocks:
        tagged = [b for b in blocks if b[0]]
        body = (tagged or blocks)[0][1]
        return body.rstrip() + "\n" if body.strip() else ""
    if "```" in text:  # opening fence with nothing after it yet
        return ""
    return text.strip() + ("\n" if text.strip() else "")


def stream_conversion(
    provider_id: str,
    model: str,
    js_code: str,
    *,
    std: str = "c++20",
    temperature: float = 0.2,
    extra_instructions: str = "",
    max_tokens: int = MAX_REPLY_TOKENS,
    info: dict | None = None,
) -> Iterator[str]:
    """Yield the accumulated raw model reply as it streams in."""
    if not js_code.strip():
        raise ValueError("Paste some JavaScript first.")
    if not model:
        raise ValueError("Pick a model first.")
    provider = get_provider(provider_id)
    if not provider.is_configured:
        raise ValueError(
            f"Set {provider.api_key_env} in your .env (free key: {provider.signup_url})."
        )

    from openai import OpenAI  # lazy import keeps helpers testable without deps

    client = OpenAI(
        base_url=provider.base_url,
        api_key=provider.api_key,
        default_headers=provider.extra_headers or None,
        timeout=120,
        max_retries=1,
    )
    stream = client.chat.completions.create(
        model=model,
        messages=build_messages(js_code, std, extra_instructions),
        temperature=temperature,
        max_tokens=max_tokens,
        stream=True,
    )
    reply = ""
    for chunk in stream:
        if not chunk.choices:
            continue
        choice = chunk.choices[0]
        finish_reason = getattr(choice, "finish_reason", None)
        if finish_reason and info is not None:
            info["finish_reason"] = finish_reason
        delta = choice.delta.content or ""
        if delta:
            reply += delta
            yield reply
