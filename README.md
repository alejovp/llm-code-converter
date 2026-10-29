# js2cpp — JavaScript → C++ with free LLMs

Paste JavaScript, pick a free model, get modern C++ back, then compile and run
both programs side by side to check the translation actually behaves the same.

```
js2cpp/
├── pyproject.toml
├── .env.example
├── src/js2cpp/
│   ├── providers.py   # free providers + live model lists
│   ├── converter.py   # prompt, streaming, code extraction
│   ├── runner.py      # compile with g++/clang++, run node/bun, compare
│   ├── examples.py
│   └── app.py         # Gradio UI
└── tests/
```

## Quick start

Requirements: [uv](https://docs.astral.sh/uv/), plus `g++` or `clang++` and
`node` or `bun` if you want the *Compile & run* check.

```bash
cp .env.example .env          # add at least one free API key
uv run js2cpp
```

Open http://127.0.0.1:7860. The first run creates `.venv`.

## Free model providers

| Provider | Key | Notes |
|---|---|---|
| OpenRouter | `OPENROUTER_API_KEY` ([get one](https://openrouter.ai/keys)) | Lists only models priced at $0 (the `:free` ones). Good coders are usually there (Qwen Coder, DeepSeek). Free models have daily request limits. |
| Groq | `GROQ_API_KEY` ([get one](https://console.groq.com/keys)) | Very fast; free tier with rate limits. |
| Google Gemini | `GEMINI_API_KEY` ([get one](https://aistudio.google.com/apikey)) | Uses Gemini's OpenAI-compatible endpoint. |
| Ollama | none | Fully local and offline. `ollama pull qwen2.5-coder:7b` is a good start. |

Model lists are fetched live from the provider when the page loads and whenever
you switch provider, so new free models show up on their own. If listing fails,
the Model list stays empty and the error is shown under it.

All four use the OpenAI-compatible chat API, so adding another provider is one
entry in `PROVIDERS` in `providers.py`.

## How it works

1. **Convert** sends a system prompt asking for one self-contained C++ file that
   prints exactly what `node` would (including JS number formatting quirks),
   and streams the reply into the editor. `<think>` blocks from reasoning
   models and surrounding chatter are stripped.
2. **Compile & run** compiles with `-std=c++20 -O2 -Wall`, runs the binary and
   the original JavaScript with the same stdin (10 s timeout each), and tells
   you whether the outputs match, plus timings.
3. If it fails, paste the compiler error into *Extra instructions* and convert
   again, or try a different model.

> **Security:** *Compile & run* executes LLM-generated code on your machine.
> The app listens on 127.0.0.1 only by default. Don't expose it publicly with
> execution enabled; set `JS2CPP_ALLOW_EXEC=0` to turn it off.

## Development

```bash
uv run pytest        # tests use a fake LLM client, no keys or network needed
uv run ruff check . && uv run ruff format .
```

## Roadmap

- Auto-repair loop: feed compile errors / output diffs back to the model.
- Compare several models on the same input.
