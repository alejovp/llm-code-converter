# MEMORY.md — js2cpp

Project memory across sessions. Maximum ~50 lines: summarize or remove anything that no
longer adds value.

## Current status

- v1 working: paste JS, pick a free LLM, stream the C++ conversion; Compile & run runs both
programs with the same stdin and compares stdout. Providers: OpenRouter, Groq, Gemini, Ollama.
226 tests pass (sandbox tests need Docker). SDD with `docs/constitution.md` (6 principles).
- Spec 001 (UI layout and button states): validated 2026-11-05 on
`feat/ui-layout-and-button-states`, pushed; PR/merge is the user's call. Accepted limits:
Stop waits for a reasoning model's first content (~58s); Provider/Model truncate just above 480px.
- Spec 003 (usage limits, `specs/003-usage-limits/`): T1-T8 implemented 2026-11-05 on
`feat/usage-limits`, pushed; validation round 1 found direct API calls skipping the limits, fixed in T9-T11
(work steps claim the admission, one job per visitor, private endpoints); round 2 found a
closed tab's queued job locking its visitor out, fixed in T12-T13 (one *running* job per
visitor, newer start replaces a waiting one, `demo.unload` frees waiting jobs); round 3
APPROVED (all 12 FRs pass). New `limits.py`; public mode =
non-loopback `HOST`. Constitution principle 5 amended (public address only with Specs 002 +
003). No own-key field (user decision).
- Spec 002 (sandboxed execution): merged to master 2026-11-05 (PR #9). T1-T10 implemented on `feat/sandbox-spec`,
pushed; validated by sdd-reviewer (round 3 APPROVED, all 11 FRs pass; Linux NFRs deferred to the VM). One throwaway Docker container per step
from local image `js2cpp-sandbox:1`. On the Oracle VM: rerun T10 checks, confirm cgroup v2
(limit names need it; v1 shows only exit codes).
- Agents: sdd-coordinator, sdd-planner, sdd-implementer, sdd-reviewer; skills sdd, feature.

## Decisions (and why)

- Gradio only, single uv project: one process, no separate frontend to maintain.
- OpenAI-compatible endpoints for every provider: a new provider is one registry entry.
- Live model lists with no fallback: free model catalogs change often, stale lists mislead.
- LLM code is untrusted, so it runs only in the Docker sandbox, locally too, with no fallback.
Docker (approved new dependency) covers macOS and Linux; nsjail is Linux-only. Windows via WSL2.
- Public site plan: Spec 003 usage limits, then an Oracle Always Free ARM VM (HF Spaces
can't run a real sandbox). App still binds to 127.0.0.1 by default.
- Spec 001: translating JS to C++ is the main job; compile & run is the check that follows.
- Specs stay small: about 10 FRs, never more than 15, at most 5 NFRs; exact values go in tables.
- Precise in-process timing was dropped 2026-11-04 (too complex); Node stays the JS runtime.

## Learnings and mistakes to avoid

- Free OpenRouter models often return 429 (shared upstream limits); expected, not a bug.
- Docker: `docker run` exits 1 (not 125) when the daemon is down and "No such image" errors
contain "daemon", so detect setup failure by the wrapper's missing `.stdout`. `sh` exports
`PWD` (wrapper unsets it). `timeout -s KILL` exits 137 like an OOM kill: use TERM + `-k 1`.
- `ruff format .` also reformats python blocks in specs: format code files, not the repo.
- Gradio 6 sends `None` for unrendered textboxes: handlers must treat `None` as `""`.
- Gradio 6 takes `css`/`theme` in `launch()`, not `gr.Blocks()`.
- Fixed height: `lines == max_lines`, plus a scoped CSS height on gr.Code's `.cm-scroller`.
- Pass system font stacks as plain strings to the theme, so no web fonts are fetched.
- In Gradio 6.31 `.then` does not run after a `gr.Error`: also attach cleanup with `.failure`.
- Gradio 6.31 shows a `gr.Error` from a `queue=False` step only as a bare "Error" (even with
`show_error=True`): steps that refuse with a message must be queued (`concurrency_limit=None`).
- Gradio exposes every chained step as an API endpoint by default: enforce limits server-side in
the step that does the work, and mark internal events `api_visibility="private"`.
- Gradio drops a queued job when its tab closes, running no code of ours: free per-session
state with `demo.unload(fn)` (fn may take `request: gr.Request`, verified live).
- Don't stop dev servers with a broad `pkill`: stop them by their own PID.
- `.gradio-container` sizes to its content: set `width: 100%` with the max-width.
- Gradio's `/cancel` waits for the job to end; a generator stops only at its next yield.
- `extract_code` returns "" while an opening fence is incomplete: never overwrite shown code.

## Next steps

- Review and merge `feat/ui-layout-and-button-states` and `feat/sandbox-spec` (user).
- Smoke-test each provider with a real key (Gemini URL still unverified).
- Auto-repair loop: send compile errors or output diffs back to the model, retry up to N.
