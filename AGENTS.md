# AGENTS.md — project context for js2cpp

## What this is
A JavaScript → C++ code converter. The user pastes JS, picks a **free** LLM
(provider + model), and gets modern C++ back. A "Compile & run" step compiles
the C++, runs both programs with the same stdin and reports whether stdout matches.

## Architecture decisions
- **Single uv project** at the repo root. Python 3.12+, package `js2cpp`
  (src layout, `uv_build` backend). Console script: `js2cpp` → `js2cpp.app:main`.
- **UI = Gradio only** (`app.py`). There is no separate frontend. Core logic stays UI-free
  so `app.py` remains a thin layer.
- All providers are reached through **OpenAI-compatible** endpoints via the
  `openai` SDK; model lists via `httpx` GET `{base_url}/models`.
- `openai` and `httpx` are imported **lazily** inside functions so the pure
  helpers and tests run without network or API keys.

## Module map (src/js2cpp/)
| File | Responsibility |
|---|---|
| `providers.py` | `Provider` dataclass + `PROVIDERS` registry (openrouter, groq, gemini, ollama). `offered_providers(public)` (public mode: only set-up providers, a key or `base_url_env` such as `OLLAMA_BASE_URL`; all if none is); `status_text(public)` shows no key names or URLs in public mode. `default_model(provider_id, models)`: the newest model matching the provider's `default_pattern` (Gemini: plain `gemini-<version>-flash`), else the first. `list_models()` fetches live on every call (page load, provider switch); on failure returns `[]` plus the error, no fallback list. Filters: `filter_openrouter` (price == 0 or `:free`, text output), `filter_chat_models` (drops whisper/tts/guard/embedding…, strips Gemini's `models/` prefix). |
| `limits.py` | Usage limits (spec 003), no Gradio import: `MAX_CHARS`, `MAX_REPLY_TOKENS`, `RUNNING`, `WAITING`, `PER_HOUR`; `size_problem()`, `is_public()`/`public_mode()` (non-loopback `HOST`), `is_quota_error()` (`status_code == 429`, or `code == "429"` for an error sent inside the stream), `quota_message()`, `is_busy_error()`/`busy_message(model)` (HTTP 503, also inside the stream), `startup_summary(runs)` (conversion limits only when runs are off); `visitor_address(headers, client_host)` (visitor IP from the `JS2CPP_CLIENT_IP_HEADER` header when set and valid, else the connection; warns once); in-memory `HourlyLimiter` (rolling hour per visitor IP, public mode only) and `JobSlots` (running + waiting per action as `Job(visitor, started_at, claimed)`, 900 s TTL); `admit()` (public mode: refused while the visitor has a running (claimed) job of the action, then the hourly limit, then the visitor's waiting jobs are replaced and a slot taken), `page_closed()` (frees a page's waiting jobs; wired with `demo.unload(on_page_closed)` in `app.py`), `claim()` (once per admitted job), `finish()`, all under one lock. |
| `converter.py` | `SYSTEM_PROMPT`/`USER_PROMPT`, `build_messages()`, `stream_conversion()` (yields accumulated reply; `max_tokens` capped, `finish_reason` reported through `info`), `extract_code()` (strips `<think>` blocks, prefers ```cpp fence, tolerates unterminated fence while streaming). `CPP_STANDARDS = c++17/20/23`. |
| `runner.py` | Every step runs in a throwaway Docker container from the local image `js2cpp-sandbox:1` (`sandbox/Dockerfile`: Debian trixie, g++ 14, Node 20); the host toolchain is never used (spec 002). `docker_args()` (no network, read-only root, only the step's temp dir at `/work`, host uid, no caps, `Limits` per step), `inner_command()` (`env -i` with PATH/HOME/LANG, `timeout`, a `sh` wrapper that sends output to `.stdout`/`.stderr` files and times the program into `.ns`). `run_js()` (node), `run_cpp()` (`g++ -std=… -O2 -Wall`, then the binary alone in a fresh dir). `limit_for()` names the limit only from evidence: no `.rc` file (killed by `timeout`) → time; the step's cgroup counters (`memory.oom_kill`, `pids.max`, read by the wrapper with shell builtins into `.events`) → memory / processes; SIGXFSZ plus a file at the cap → file size; a bare exit code never counts, since programs may exit 124/137/… themselves. `--pull never`. `sandbox_problem()` (cached startup check), 20k output clip, `outputs_match()` (ignores trailing whitespace), `execution_allowed()` via `JS2CPP_ALLOW_EXEC`. |
| `examples.py` | Sample JS snippets for the UI. |
| `app.py` | Gradio Blocks (handlers treat `None` inputs as `""`; Gradio 6 sends `None` for unrendered textboxes): provider/model dropdowns (listed models only), streaming Convert + Stop, options (std, temperature, extra instructions, stdin), Compile & run with verdict. Content width fixed at min(1200px, viewport) and centred, responsive layout at 480px. Editors fixed at 22 lines (`lines=max_lines` plus a scoped CSS height on `.cm-scroller`, because Gradio re-measures line height after the first edit) and outputs at 12 (via `lines=max_lines`), both scroll inside. Buttons enabled only when usable: one pure `control_states()` rule plus a busy `gr.State`, with start → work → finish chains; the start steps check size, hourly and busy limits through `limits` and refuse with `gr.Error` (they are queued with `concurrency_limit=None`, because Gradio 6.31 shows a `gr.Error` from a `queue=False` step only as a bare "Error"), the work steps are attached with `.success` (explicitly only after an accepted start) and carry `concurrency_limit` 4 / 2, the work steps re-check sizes and `limits.claim()` the admitted job before any provider or sandbox call (so a direct call is refused with `NOT_STARTED`) and free the slot in `finally` when they claimed it, the finish steps also free it, and all eight convert/run events have `api_visibility="private"` (not API endpoints); `finish` is attached with both `.then` and `.failure` (in Gradio 6.31 `.then` doesn't run after a `gr.Error`). Verdict is a tinted `gr.HTML` strip built by `verdict_html()`. The model dropdown starts on `default_model()`; a 503 during conversion shows `busy_message()`. In public mode a model-listing error goes to the log and visitors see `MODELS_UNAVAILABLE`. `can_run()` (execution allowed and sandbox ready) decides at build time whether the run button, stdin box, verdict and outputs row are shown, and picks the subtitle and done status (`SUBTITLE`/`DONE` or their `_CONVERT_ONLY` variants). Theme (system fonts, no web fonts) and CSS go to `launch()` via `launch_options()`. Loads `.env` via `find_dotenv(usecwd=True)`. |

## Config (.env at repo root, see .env.example)
`OPENROUTER_API_KEY`, `GROQ_API_KEY`, `GEMINI_API_KEY`, `OLLAMA_BASE_URL`,
`DEFAULT_PROVIDER` (default gemini), `JS2CPP_ALLOW_EXEC` (default 1), `HOST` (default 127.0.0.1; non-loopback =
public mode), `PORT` (7860). Behind a proxy, Gradio's server reads `FORWARDED_ALLOW_IPS`
(by default the loopback addresses) to trust `X-Forwarded-For`; `JS2CPP_CLIENT_IP_HEADER`
(unset by default) names a proxy header that holds the visitor IP instead (Render: Cloudflare's
`CF-Connecting-IP`), see `limits.visitor_address()`. Provider keys may also come
from the host's secret environment variables (e.g. Render environment secrets).

## Commands
```bash
cp .env.example .env                       # add at least one key
docker build -t js2cpp-sandbox:1 sandbox/  # once, for Compile & run
uv run js2cpp                              # launch Gradio at http://127.0.0.1:7860
uv run pytest                              # 262 tests, fake LLM client; sandbox tests need Docker
uv run ruff check . && uv run ruff format .
```

## Status
- Runs with real Gradio (6.31, locked in `uv.lock`) and converts with real models.
  262 tests pass (with Docker running and the sandbox image built).
- Free OpenRouter models often return `429 - Provider returned error` (shared upstream
  rate limits); that's expected, not a bug.
- OpenRouter and Gemini verified with real keys (2026-11-28). A free OpenRouter key without
  credits allows 50 free-model requests a day across all free models (1,000 after a one-time
  $10 credit purchase); the 429 says `free-models-per-day`. Google lists some Gemini models a
  new key can't call (404) and busy ones answer 503.
- Public site: a Convert-only free Render web service (`render.yaml` at the root,
  `deploy/render/Dockerfile`) at https://js2cpp.onrender.com: `HOST=0.0.0.0`,
  `JS2CPP_ALLOW_EXEC=0`, `JS2CPP_CLIENT_IP_HEADER=CF-Connecting-IP` (Cloudflare sits in
  front of Render, so the connection address changes per request), keys as Render secrets
  (`sync: false`). Redeploys on merges to master that touch the app or deploy files.
  Live since 2026-11-28; all post-deploy checks in `deploy/render/README.md` passed.

## Next steps (in order)
1. Smoke-test Groq with a real key.
2. Auto-repair loop: on compile error or output mismatch, send the error/diff back to the
   model and retry up to N times (new function in `converter.py`, button/toggle in UI).
3. Public Compile & run on an Oracle Always Free ARM VM (HTTPS reverse proxy, `HOST`
   public; launch script on `feat/oracle-vm-script`); rerun the spec 002 T10 checks there
   and confirm cgroup v2.
4. Nice to have: compare several models on the same input.

## Conventions
- Keep core modules free of UI imports; `app.py` stays thin.
- New providers = one `Provider(...)` entry; must be OpenAI-compatible.
- Tests must not need network or keys (mock `openai` via `sys.modules`, see `tests/test_streaming.py`).
- Ruff: line length 100, E501 ignored, `ruff format` for code.
- The app binds to 127.0.0.1 by default; executed code runs only inside the Docker sandbox,
  with no unsandboxed fallback. A public `HOST` turns on public mode (hourly limits per
  visitor, spec 003); a public site without the sandbox must run with `JS2CPP_ALLOW_EXEC=0`.
- On Windows, js2cpp runs inside WSL2; native Windows is not supported.

## Workflow
- `docs/constitution.md` holds the non-negotiable principles; read it before any change.
- New features follow Spec-Driven Development (`sdd` skill, run with `@sdd-coordinator`),
  with one directory per spec in `specs/NNN-name/`.
- Small changes use `/feature <description>`: plan first, no files touched until approved.
- Skills live in `.claude/skills/`; `.agents/skills` is a symlink to it for other agents.

## Memory
- At the start, read `MEMORY.md` to learn the project status and the decisions made.
- When you finish a task, update it: current status, important decisions (with their why)
  and mistakes to avoid.
- Keep it short (maximum ~50 lines): summarize or remove anything that no longer adds value.
- If something becomes a permanent rule, propose moving it to `AGENTS.md` instead of
  leaving it in memory.
- Never store sensitive data (keys, tokens, personal data).
