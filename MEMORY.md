# MEMORY.md — js2cpp

Project memory across sessions. Maximum ~50 lines: summarize or remove anything that no
longer adds value.

## Current status

- v1 working: paste JS, pick a free LLM, stream the C++ conversion; Compile & run runs both
programs with the same stdin and compares stdout. Providers: OpenRouter, Groq, Gemini, Ollama.
256 tests pass (sandbox tests need Docker). SDD with `docs/constitution.md` (6 principles).
- Spec 001 (UI layout and button states): validated 2026-11-05 on
`feat/ui-layout-and-button-states`; merge is the user's call. Accepted: Stop waits for a
reasoning model's first content (~58s); Provider/Model truncate just above 480px.
- Spec 003 (usage limits, `limits.py`): on master. Accepted: a waiting job whose connection
drops without a page unload counts until the visitor's next start or 900 s.
- Convert-only public site live at https://js2cpp.onrender.com (Render, 2026-11-28); visitor
IP from `CF-Connecting-IP` (`fix/render-visitor-ip`), live checks pending after redeploy. Spec 004 (Oracle VM, `feat/deployment`)
and `feat/oracle-vm-script` wait: no A1 capacity in Madrid.

## Decisions (and why)

- LLM code is untrusted, so it runs only in the Docker sandbox, locally too, with no fallback.
Docker (approved dependency) covers macOS and Linux; nsjail is Linux-only. Windows via WSL2.
- Public site now: Convert-only Render free web service (exec off, so no sandbox is needed).
HF Spaces dropped 2026-11-27 (free CPU-basic Spaces need PRO since Jul 2026); Render approved.
Principle 5 amended 2026-11-27: a public address needs Spec 003, plus Spec 002 only when
Compile & run is on; keys may come from host secret env vars. Public Compile & run = Oracle VM.
- Visitors don't enter their own API keys (user decision 2026-11-05).
- Translating JS to C++ is the main job; compile & run is the check that follows.

## Learnings and mistakes to avoid

- Free OpenRouter models often return 429 (shared upstream limits); expected, not a bug.
- Docker: daemon down makes `docker run` exit 1 (not 125), so detect setup failure by missing
wrapper output files; `timeout -s KILL` exits 137 like an OOM kill.
- Never name a sandbox limit from an exit code alone: use the cgroup counters and `.rc` evidence.
- Gradio 6.31: `.then` doesn't run after a `gr.Error` (attach cleanup with `.failure` too); a
`gr.Error` from a `queue=False` step shows only a bare "Error", so refusing steps must be queued.
- Render sits behind Cloudflare: the connection address is a Cloudflare server that changes per
request, so even private-range `FORWARDED_ALLOW_IPS` gave one visitor many identities (live test
2026-11-28). Count visitors by `CF-Connecting-IP` (`JS2CPP_CLIENT_IP_HEADER`). Test the
one-running-job rule with two browser sessions: it shows the identity without any logging.
- Gradio exposes every chained step as an API endpoint: enforce limits in the step that does the
work and mark internal events `api_visibility="private"`.
- Gradio drops a queued job when its tab closes, running none of our code: free per-session
state with `demo.unload(fn)` (fn may take `request: gr.Request`).
- Gradio's `/cancel` waits for the job to end; a generator stops only at its next yield.
- `extract_code` returns "" while an opening fence is incomplete: never overwrite shown code.
- `ruff format .` also reformats python blocks in specs: format code files, not the repo.
- Stop dev servers by their own PID, never with a broad `pkill`; delete `.playwright-mcp/`.

## Next steps

- Review and merge `feat/ui-layout-and-button-states` and `feat/render-deploy` (user).
- Create the Render service (New → Blueprint), add keys, run the checks in deploy/render/README.md.
- Later, Oracle VM for public Compile & run: HTTPS proxy, Spec 002 T10 checks, cgroup v2.
- Smoke-test each provider with a real key (Gemini URL still unverified).
- Auto-repair loop: send compile errors or output diffs back to the model, retry up to N.
