# MEMORY.md — js2cpp

Project memory across sessions. Maximum ~50 lines: summarize or remove anything that no
longer adds value.

## Current status

- v1 working: paste JS, pick a free LLM, stream the C++ conversion; Compile & run runs both
programs with the same stdin and compares stdout. Providers: OpenRouter, Groq, Gemini, Ollama.
262 tests pass (sandbox tests need Docker). SDD with `docs/constitution.md` (6 principles).
- Spec 001 (UI layout and button states): validated 2026-11-05 on
`feat/ui-layout-and-button-states`; merge is the user's call. Accepted: Stop waits for a
reasoning model's first content (~58s); Provider/Model truncate just above 480px.
- Spec 003 (usage limits, `limits.py`): on master. Accepted: a waiting job whose connection
drops without a page unload counts until the visitor's next start or 900 s.
- Convert-only site live at https://js2cpp.onrender.com (Render, 2026-11-28), checks passed.
Spec 004 (Oracle VM, `feat/deployment`) and `feat/oracle-vm-script` wait: no A1 capacity.

## Decisions (and why)

- LLM code is untrusted, so it runs only in the Docker sandbox, locally too, with no fallback.
Docker (approved dependency) covers macOS and Linux; nsjail is Linux-only. Windows via WSL2.
- Public site: Convert-only Render free service (exec off, no sandbox needed); HF Spaces dropped
2026-11-27 (free CPU-basic Spaces need PRO). Principle 5 amended: public needs Spec 003, plus
Spec 002 only with Compile & run; keys may come from host secrets. Public runs = Oracle VM.
- Visitors don't enter their own API keys (user decision 2026-11-05).
- Default provider is Gemini (user decision 2026-11-28): verified, and OpenRouter's free key
allows only 50 requests a day. `DEFAULT_PROVIDER` overrides it.
- Translating JS to C++ is the main job; compile & run is the check that follows.

## Learnings and mistakes to avoid

- Free OpenRouter models often return 429 (shared upstream limits); expected, not a bug. A key
without credits also stops at 50 free-model requests/day (`free-models-per-day`, resets 00:00
UTC), shared by every site visitor: testing on the live key used it up on 2026-11-28.
- Docker: daemon down makes `docker run` exit 1 (not 125), so detect setup failure by missing
wrapper output files; `timeout -s KILL` exits 137 like an OOM kill.
- Never name a sandbox limit from an exit code alone: use the cgroup counters and `.rc` evidence.
- Gradio 6.31: `.then` doesn't run after a `gr.Error` (attach cleanup with `.failure` too); a
`gr.Error` from a `queue=False` step shows only a bare "Error", so refusing steps must be queued.
- Render sits behind Cloudflare (connection address changes per request): count visitors by
`CF-Connecting-IP` (`JS2CPP_CLIENT_IP_HEADER`); Cloudflare 403s a client-sent one. Check the
identity live with two browser sessions and the one-running-job rule (no logging needed).
- Gradio exposes every chained step as an API endpoint: enforce limits in the step that does the
work and mark internal events `api_visibility="private"`.
- Gradio drops a queued job when its tab closes, running none of our code: free per-session
state with `demo.unload(fn)` (fn may take `request: gr.Request`).
- Gradio's `/cancel` waits for the job to end; a generator stops only at its next yield.
- `extract_code` returns "" while an opening fence is incomplete: never overwrite shown code.
- `ruff format .` also reformats python blocks in specs: format code files, not the repo.
- Stop dev servers by their own PID, never with a broad `pkill`; delete `.playwright-mcp/`.

## Next steps

- Review and merge `feat/ui-layout-and-button-states` (user).
- Later, Oracle VM for public Compile & run: HTTPS proxy, Spec 002 T10 checks, cgroup v2.
- Smoke-test Groq with a real key (OpenRouter and Gemini verified 2026-11-28).
- Auto-repair loop: send compile errors or output diffs back to the model, retry up to N.
