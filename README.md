# js2cpp — JavaScript → C++ with free LLMs

Paste JavaScript, pick a free model, get modern C++ back, then compile and run
both programs side by side to check the translation actually behaves the same.

> **For the moment, *Compile & run* is only available when you run js2cpp on
> your own machine** (it needs Docker for its sandbox). The public site on
> Render is Convert-only: it converts JavaScript to C++ but never compiles or
> runs code. It sleeps when idle, so the first visit after a quiet spell takes
> about 1–2 minutes.

```
js2cpp/
├── pyproject.toml
├── .env.example
├── sandbox/Dockerfile # image with g++ and node for Compile & run
├── src/js2cpp/
│   ├── providers.py   # free providers + live model lists
│   ├── converter.py   # prompt, streaming, code extraction
│   ├── runner.py      # compile and run in a Docker sandbox, compare
│   ├── examples.py
│   └── app.py         # Gradio UI
└── tests/
```

## Quick start

```bash
git clone https://github.com/alejovp/llm-code-converter.git
cd llm-code-converter
```

Requirements: [uv](https://docs.astral.sh/uv/). For the *Compile & run* check,
also install Docker (Docker Desktop, OrbStack or Docker Engine) and build the
sandbox image once:

```bash
docker build -t js2cpp-sandbox:1 sandbox/
```

On Linux, your user must be in the `docker` group
(`sudo usermod -aG docker $USER`, then log in again).

```bash
cp .env.example .env          # add at least one free API key
uv run js2cpp
```

Open http://127.0.0.1:7860. The first run creates `.venv`. Without Docker or
the image, converting still works, *Compile & run* is hidden, and the terminal
says what is missing.

On Windows, run js2cpp inside WSL2 with Docker Desktop's WSL integration turned
on; native Windows is not supported.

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
2. **Compile & run** (local only for now) compiles with `g++ -std=c++20 -O2 -Wall`, runs the binary
   and the original JavaScript with `node` and the same stdin, and tells you
   whether the outputs match, plus timings. Each step runs in its own throwaway
   container (see Security).
3. If it fails, paste the compiler error into *Extra instructions* and convert
   again, or try a different model.

> **Security:** *Compile & run* executes code written by an LLM or pasted by a
> user, so it always runs inside the Docker sandbox, never directly on your
> machine. Each step (JS run, C++ compile, C++ run) gets a fresh container with
> no network, a read-only system, only its own work folder, no API keys or
> other environment variables, no root rights, and limits on time, CPU, memory,
> processes and file size:
>
> | Limit | JS run | C++ compile | C++ run |
> |---|---|---|---|
> | Time (wall and CPU) | 10 s | 60 s | 10 s |
> | Memory | 512 MiB | 1 GiB | 256 MiB |
> | Processes + threads | 32 | 32 | 16 |
> | Largest file written | 16 MiB | 64 MiB | 16 MiB |
>
> The app listens on 127.0.0.1 only by default. Set `JS2CPP_ALLOW_EXEC=0` to
> turn *Compile & run* off entirely (its button, stdin box, verdict and output panels
> are hidden, as they are when the sandbox is unavailable).

## Usage limits and public mode

These limits keep a shared site fair to everyone and protect the free provider
quota and the server. They always apply:

| Limit | Value |
|---|---|
| JavaScript size | 20,000 characters |
| Extra instructions size | 1,000 characters |
| C++ size for Compile & run | 100,000 characters |
| stdin size | 65,536 characters |
| Model reply length | 8,192 tokens (the status warns if the reply was cut) |
| Running at once, all visitors | 4 conversions, 2 Compile & runs |
| Waiting per action, all visitors | 20 (then "The site is busy") |

**Public mode** turns on by itself when `HOST` is not a loopback address (for
example `HOST=0.0.0.0`). It adds limits per visitor IP: **20 conversions and
60 Compile & runs per rolling hour**, and **one running job of each kind at a
time** (a new start replaces the visitor's job that is still waiting; closing or
reloading the page frees its waiting jobs). The app prints the active limits at
startup. Locally (the default
`127.0.0.1`) there are no per-visitor limits. The counts are kept in memory and
reset when the app restarts. Public mode also offers only the providers that are
set up (a key, or `OLLAMA_BASE_URL` for Ollama), since visitors can't add keys; if
none is, all are listed as not available. Visitors never see key names, provider
URLs or model-listing error details (the details go to the server log), and when
*Compile & run* is unavailable the startup line lists conversion limits only.

Conversions and Compile & runs can only be started from the page. Their events
are not published as API endpoints, and the server runs a job only if the page's
start step admitted and counted it. A script calling the work step directly gets
"This request was not started from the page."

When a provider's free quota is used up (HTTP 429, also when the provider
reports it inside the reply stream), the app says so and suggests another model
or provider.

Behind a reverse proxy on the same machine (for example Caddy), the visitor IP
comes from the proxy's `X-Forwarded-For` header. Gradio's web server trusts
that header only from addresses in `FORWARDED_ALLOW_IPS` (by default the
loopback addresses), so with that setup visitors can't fake their IP. Behind a
proxy that isn't on the same machine (such as Render), whether the header can be
faked depends on that proxy; see the Render guide.

A Convert-only public site runs as a free Render web service (no code is executed
there, so no sandbox is needed); see [deploy/render/README.md](deploy/render/README.md).

## Development

```bash
uv run pytest        # tests use a fake LLM client, no keys or network needed;
                     # sandbox tests skip unless Docker runs and the image is built
uv run ruff check . && uv run ruff format .
```

## Roadmap

- Auto-repair loop: feed compile errors / output diffs back to the model.
- Compare several models on the same input.
