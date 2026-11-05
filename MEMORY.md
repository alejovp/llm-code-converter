# MEMORY.md — js2cpp

Project memory across sessions. Maximum ~50 lines: summarize or remove anything that no
longer adds value.

## Current status

- v1 working: paste JS, pick a free LLM, stream the C++ conversion; Compile & run runs both
programs with the same stdin and compares stdout. Providers: OpenRouter, Groq, Gemini, Ollama.
226 tests pass (sandbox tests need Docker). SDD with `docs/constitution.md` (6 principles).
- Spec 001 (UI layout and button states): validated 2026-11-05 on
`feat/ui-layout-and-button-states`; merge is the user's call. Accepted: Stop waits for a
reasoning model's first content (~58s); Provider/Model truncate just above 480px.
- Spec 002 (Docker sandbox for every Compile & run step): merged 2026-11-05 (PR #9). On the
Oracle VM: rerun its T10 checks and confirm cgroup v2 (limit names need it).
- Spec 003 (usage limits, `limits.py`): validated 2026-11-05 (round 3 APPROVED, 12 FRs) on
`feat/usage-limits`; merge is the user's call. Accepted: a waiting job whose connection drops
without a page unload counts until the visitor's next start or 900 s.

## Decisions (and why)

- LLM code is untrusted, so it runs only in the Docker sandbox, locally too, with no fallback.
Docker (approved dependency) covers macOS and Linux; nsjail is Linux-only. Windows via WSL2.
- Public site: Oracle Always Free ARM VM (HF Spaces can't run a real sandbox). A public address
needs Specs 002 + 003 (constitution principle 5); public mode = non-loopback `HOST`.
- Visitors don't enter their own API keys (user decision 2026-11-05).
- Translating JS to C++ is the main job; compile & run is the check that follows.
- Precise in-process timing was dropped 2026-11-04 (too complex); Node stays the JS runtime.

## Learnings and mistakes to avoid

- Free OpenRouter models often return 429 (shared upstream limits); expected, not a bug.
- Docker: `docker run` exits 1 (not 125) when the daemon is down, so detect setup failure by the
wrapper's missing output files; `sh` exports `PWD`; `timeout -s KILL` exits 137 like an OOM kill.
- Never name a sandbox limit from an exit code alone: use the cgroup counters and `.rc` evidence.
- Gradio 6.31: `.then` doesn't run after a `gr.Error` (attach cleanup with `.failure` too); a
`gr.Error` from a `queue=False` step shows only a bare "Error", so refusing steps must be queued.
- Gradio exposes every chained step as an API endpoint: enforce limits in the step that does the
work and mark internal events `api_visibility="private"`.
- Gradio drops a queued job when its tab closes, running none of our code: free per-session
state with `demo.unload(fn)` (fn may take `request: gr.Request`).
- Gradio's `/cancel` waits for the job to end; a generator stops only at its next yield.
- `extract_code` returns "" while an opening fence is incomplete: never overwrite shown code.
- `ruff format .` also reformats python blocks in specs: format code files, not the repo.
- Stop dev servers by their own PID, never with a broad `pkill`; delete `.playwright-mcp/`.

## Next steps

- Review and merge `feat/ui-layout-and-button-states` and `feat/usage-limits` (user).
- Deploy on the Oracle VM: HTTPS reverse proxy, public `HOST`, Spec 002 Linux checks.
- Smoke-test each provider with a real key (Gemini URL still unverified).
- Auto-repair loop: send compile errors or output diffs back to the model, retry up to N.
