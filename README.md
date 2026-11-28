# js2cpp — JavaScript → C++ with free LLMs

Paste JavaScript, pick a free model, get modern C++ back, then compile and run
both programs to check they behave the same.

> ***Compile & run* works only when you run js2cpp locally** (it needs Docker).
> The public site on Render is Convert-only and never runs code; after a quiet
> spell its first visit takes 1–2 minutes to wake up.

```
js2cpp/
├── pyproject.toml
├── .env.example
├── sandbox/Dockerfile # g++ and node image for Compile & run
├── src/js2cpp/
│   ├── providers.py   # free providers + live model lists
│   ├── converter.py   # prompt, streaming, code extraction
│   ├── runner.py      # compile and run in a Docker sandbox, compare
│   ├── examples.py
│   └── app.py         # Gradio UI
└── tests/
```

## Quick start

Requires [uv](https://docs.astral.sh/uv/). *Compile & run* also needs Docker
(Docker Desktop, OrbStack or Docker Engine; on Linux, add your user to the
`docker` group and log in again).

```bash
git clone https://github.com/alejovp/llm-code-converter.git
cd llm-code-converter
docker build -t js2cpp-sandbox:1 sandbox/   # once, for Compile & run
cp .env.example .env                        # add at least one free API key
uv run js2cpp                               # http://127.0.0.1:7860
```

Without Docker or the image, converting still works, *Compile & run* is hidden
and the terminal says what is missing. On Windows, use WSL2 with Docker Desktop's
WSL integration; native Windows is not supported.

## Free model providers

| Provider | Key | Notes |
|---|---|---|
| OpenRouter | `OPENROUTER_API_KEY` ([get one](https://openrouter.ai/keys)) | Only $0 (`:free`) models; good coders such as Qwen Coder and DeepSeek. Daily request limits. |
| Groq | `GROQ_API_KEY` ([get one](https://console.groq.com/keys)) | Very fast; rate-limited free tier. |
| Google Gemini | `GEMINI_API_KEY` ([get one](https://aistudio.google.com/apikey)) | Gemini's OpenAI-compatible endpoint. |
| Ollama | none | Local and offline; try `ollama pull qwen2.5-coder:7b`. |

Model lists are fetched live on page load and on each provider switch; if that
fails, the list stays empty and the error is shown. All four use the
OpenAI-compatible chat API, so a new provider is one entry in `PROVIDERS`
(`providers.py`).

## How it works

1. **Convert** asks for one self-contained C++ file that prints exactly what
   `node` would (JS number formatting included) and streams it into the editor,
   stripping `<think>` blocks and chatter.
2. **Compile & run** (local only) builds with `g++ -std=c++20 -O2 -Wall`, runs
   the binary and the JavaScript (`node`) with the same stdin, and reports whether
   the outputs match, with timings.
3. If it fails, paste the compiler error into *Extra instructions* and convert
   again, or try another model.

> **Security:** *Compile & run* executes LLM- or user-written code, so every step
> (JS run, C++ compile, C++ run) runs in a fresh Docker container: no network,
> read-only system, only its own work folder, no API keys or other environment
> variables, no root, and these limits:
>
> | Limit | JS run | C++ compile | C++ run |
> |---|---|---|---|
> | Time (wall and CPU) | 10 s | 60 s | 10 s |
> | Memory | 512 MiB | 1 GiB | 256 MiB |
> | Processes + threads | 32 | 32 | 16 |
> | Largest file written | 16 MiB | 64 MiB | 16 MiB |
>
> The app listens on 127.0.0.1 by default. `JS2CPP_ALLOW_EXEC=0` turns
> *Compile & run* off (its button, stdin, verdict and output panels are hidden,
> as when the sandbox is unavailable).

## Usage limits and public mode

Always on, to keep a shared site fair and protect the free quotas:

| Limit | Value |
|---|---|
| JavaScript size | 20,000 characters |
| Extra instructions size | 1,000 characters |
| C++ size for Compile & run | 100,000 characters |
| stdin size | 65,536 characters |
| Model reply length | 8,192 tokens (the status warns if the reply was cut) |
| Running at once, all visitors | 4 conversions, 2 Compile & runs |
| Waiting per action, all visitors | 20 (then "The site is busy") |

**Public mode** turns on when `HOST` isn't a loopback address (e.g. `0.0.0.0`):

- Per visitor IP: **20 conversions and 60 Compile & runs per rolling hour**, and
  **one running job of each kind**; a new start replaces the visitor's waiting
  job, and closing or reloading the page frees it. Counts live in memory and
  reset on restart.
- Only providers that are set up are offered (a key, or `OLLAMA_BASE_URL`);
  if none is, all are shown as not available. Visitors never see key names,
  provider URLs or listing errors (those go to the server log).
- The app prints the active limits at startup (conversion limits only when
  *Compile & run* is unavailable).

Everywhere: jobs start only from the page (their events aren't API endpoints,
and a direct call gets "This request was not started from the page."), and a
used-up free quota (HTTP 429, also inside the stream) is reported with a
suggestion to switch model or provider.

Behind a proxy, the visitor IP comes from `X-Forwarded-For`, trusted only from
addresses in `FORWARDED_ALLOW_IPS` (default: loopback, which suits a proxy on the
same machine such as Caddy). The Convert-only public site runs as a free Render
web service; see [deploy/render/README.md](deploy/render/README.md) for setup and
how its proxy is handled.

## Development

```bash
uv run pytest        # fake LLM client, no keys or network needed;
                     # sandbox tests skip unless Docker runs and the image is built
uv run ruff check . && uv run ruff format .
```

## Roadmap

- Auto-repair loop: feed compile errors / output diffs back to the model.
- Compare several models on the same input.
