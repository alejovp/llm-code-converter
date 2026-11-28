# js2cpp — JavaScript → C++ with free LLMs

js2cpp translates JavaScript programs into modern C++ using free AI models
(LLMs). You paste some JavaScript, choose a model, and the C++ version appears
as the model writes it. Then you can check the translation: js2cpp compiles the
C++, runs both programs with the same input and tells you whether they print the
same thing.

**Try it online:** <https://js2cpp.onrender.com>

> **What the online version can't do (yet).** Running code means running
> programs that someone else (or an AI) wrote, which is risky on a public server.
> So the online site only **converts**; the **Compile & run** check works when you
> run js2cpp on your own computer. The site is on a free plan that sleeps when
> nobody uses it, so the first visit after a quiet spell can take 1–2 minutes.

## How the project is organised

```
js2cpp/
├── pyproject.toml     # project settings and dependencies (managed with uv)
├── .env.example       # template for your API keys
├── sandbox/Dockerfile # recipe for the isolated box where code runs
├── src/js2cpp/
│   ├── providers.py   # which AI services we can use, and their model lists
│   ├── converter.py   # the instructions sent to the model, and reading its answer
│   ├── runner.py      # compiling and running both programs safely, comparing output
│   ├── limits.py      # usage limits so a shared site stays fair
│   ├── examples.py    # sample programs you can load with one click
│   └── app.py         # the web page (built with Gradio)
└── tests/             # automated tests
```

Everything is Python. The web page is made with [Gradio](https://www.gradio.app),
a library that builds web interfaces from Python code, so there is no separate
frontend project.

## Run it on your computer

You need [uv](https://docs.astral.sh/uv/), a tool that installs Python and the
project's dependencies for you. For the **Compile & run** check you also need
Docker (Docker Desktop, OrbStack or Docker Engine). On Linux, add your user to
the `docker` group (`sudo usermod -aG docker $USER`) and log in again.

```bash
git clone https://github.com/alejovp/llm-code-converter.git
cd llm-code-converter
docker build -t js2cpp-sandbox:1 sandbox/   # once: builds the box where code runs
cp .env.example .env                        # then put at least one API key in .env
uv run js2cpp                               # starts the app
```

Open <http://127.0.0.1:7860> in your browser. If Docker or the sandbox image is
missing, converting still works, the Compile & run button is hidden, and the
terminal tells you what is missing. On Windows, run everything inside WSL2 with
Docker Desktop's WSL integration turned on; plain Windows is not supported.

## Getting a free model

js2cpp doesn't include an AI model; it talks to online services that offer free
ones. Each service gives you an **API key** (a password for programs) that you put
in `.env`. You only need one.

| Service | Key in `.env` | What to know |
|---|---|---|
| OpenRouter | `OPENROUTER_API_KEY` ([get one](https://openrouter.ai/keys)) | Many models; js2cpp lists only the free (`:free`) ones, including good coders such as Qwen Coder and DeepSeek. A free key allows 50 free-model requests a day (1,000 after a one-time $10 credit purchase). |
| Groq | `GROQ_API_KEY` ([get one](https://console.groq.com/keys)) | Very fast; the free tier limits requests per minute. |
| Google Gemini | `GEMINI_API_KEY` ([get one](https://aistudio.google.com/apikey)) | Google's models, through their OpenAI-compatible endpoint. |
| Ollama | none | Runs models on your own computer, offline. Start with `ollama pull qwen2.5-coder:7b`. |

The list of models is fetched from the service each time the page loads or you
switch service, so new free models appear by themselves. If the list can't be
fetched, it stays empty and the reason is shown below it.

All four services understand the same request format (the "OpenAI-compatible"
chat API), so adding another one is a single entry in `PROVIDERS` in
`providers.py`.

## What happens when you click the buttons

1. **Convert** sends your JavaScript to the model with instructions: write one
   complete C++ file that prints exactly what Node.js would print for the same
   program (including how JavaScript formats numbers). The answer is shown as it
   arrives. Some models "think out loud" in `<think>` blocks or add comments
   around the code; js2cpp removes that and keeps only the C++.
2. **Compile & run** (on your computer only) compiles the C++ with
   `g++ -std=c++20 -O2 -Wall`, runs it, runs the original JavaScript with Node.js,
   gives both the same input (the *stdin* box), and tells you whether the outputs
   match and how long each took.
3. If they don't match or the C++ doesn't compile, paste the compiler error into
   *Extra instructions* and convert again, or try another model.

### Why running code is done in a sandbox

The C++ was written by an AI and the JavaScript may come from anyone, so
js2cpp never runs it directly on your computer. Each step (running the
JavaScript, compiling the C++, running the C++) happens inside a fresh Docker
container, a small isolated Linux box that is thrown away afterwards. Inside it
there is no network, the system files can't be changed, only the step's own work
folder is visible, there are no API keys or other settings, no administrator
rights, and these limits:

| Limit | Running JS | Compiling C++ | Running C++ |
|---|---|---|---|
| Time (wall clock and CPU) | 10 s | 60 s | 10 s |
| Memory | 512 MiB | 1 GiB | 256 MiB |
| Processes + threads | 32 | 32 | 16 |
| Largest file written | 16 MiB | 64 MiB | 16 MiB |

By default the app only accepts connections from your own computer
(`127.0.0.1`). Setting `JS2CPP_ALLOW_EXEC=0` switches Compile & run off
completely: its button, the stdin box, the verdict and the output panels
disappear, the same as when Docker isn't available.

## Limits: keeping a shared site fair

Free AI services limit how much each key can be used, and a public site is
shared by everyone. These limits always apply:

| Limit | Value |
|---|---|
| JavaScript size | 20,000 characters |
| Extra instructions size | 1,000 characters |
| C++ size for Compile & run | 100,000 characters |
| stdin size | 65,536 characters |
| Model reply length | 8,192 tokens (the status warns if the reply was cut) |
| Running at the same time, all visitors | 4 conversions, 2 Compile & runs |
| Waiting in line, all visitors | 20 per action (then "The site is busy") |

**Public mode** is for when the app is on the internet. It turns on by itself
when `HOST` is anything other than your own computer (for example `0.0.0.0`,
which means "accept connections from anywhere"), and adds:

- **Per visitor:** 20 conversions and 60 Compile & runs per hour, and one running
  job of each kind at a time. Starting a new one replaces a job that is still
  waiting in line, and closing or reloading the page frees it. Visitors are told
  apart by their IP address. The counts are kept in memory, so they reset when the
  app restarts.
- **Only working services are offered.** Visitors can't add keys, so the list
  shows only the services that have one (or Ollama, if `OLLAMA_BASE_URL` is set).
  If none has, all are shown as not available. Visitors never see key names,
  server addresses or detailed errors; those go to the server log.
- **A summary at startup:** the app prints the active limits when it starts
  (only the conversion limits when Compile & run is off).

Two more protections, always on: a conversion or run can only be started from
the page itself (a script calling the server directly gets "This request was not
started from the page."), and when a service's free quota is used up (HTTP error
429), the app says so and suggests another model or service.

### Finding the visitor's IP behind a proxy

On the internet the app usually sits behind a **proxy**, a server that receives
the visitor's request and passes it on. The app then sees the proxy's address
instead of the visitor's, and every visitor would look the same. Proxies solve
this by adding headers with the real address, but a visitor can also send those
headers with made-up values, so the app must know which ones to trust:

- `X-Forwarded-For` is trusted only when the request comes from an address listed
  in `FORWARDED_ALLOW_IPS` (by default only your own computer, which suits a proxy
  such as Caddy running on the same machine).
- `JS2CPP_CLIENT_IP_HEADER` names a header that the proxy always sets itself. The
  online site uses Cloudflare's `CF-Connecting-IP`, because on Render the requests
  pass through Cloudflare. Only set it when every request goes through that proxy.

The online site runs as a free web service on [Render](https://render.com); how
it is set up, deployed and checked is in
[deploy/render/README.md](deploy/render/README.md).

## For developers

```bash
uv run pytest        # runs the tests; no API keys or internet needed (the AI is faked);
                     # sandbox tests are skipped unless Docker runs and the image is built
uv run ruff check . && uv run ruff format .   # code style checks and formatting
```

Project rules are in `docs/constitution.md`, and `AGENTS.md` describes each
module in detail.

## Ideas for later

- Auto-repair: when the C++ doesn't compile or the outputs differ, send the error
  back to the model and let it try again.
- Compare several models on the same JavaScript.
