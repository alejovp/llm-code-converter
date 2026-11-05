# MEMORY.md — js2cpp

Project memory across sessions. Maximum ~50 lines: summarize or remove anything that no
longer adds value.

## Current status

- v1 working: paste JS, pick a free LLM (provider + model), stream the C++ conversion.
- Compile & run: compiles the C++, runs both programs with the same stdin and reports
whether stdout matches.
- Providers: OpenRouter, Groq, Gemini, Ollama. 138 tests pass (sandbox tests need Docker).
- SDD adopted: `docs/constitution.md` approved (6 principles).
- Spec 001 (UI layout and button states, `specs/001-ui-layout-and-button-states/`): spec, plan
and tasks approved 2026-11-04; implemented and validated (all 14 FRs pass) 2026-11-05 on branch
`feat/ui-layout-and-button-states`, pushed; PR/merge is the user's call.
- Known limitations (accepted): Stop waits for the model's first content with reasoning models
(~58s seen); Provider/Model values truncate just above 480px.
- Spec 002 (sandboxed execution, `specs/002-sandboxed-execution/`): T1-T10 implemented
2026-11-05 on branch `feat/sandbox-spec`, pushed; next is the validation phase
(sdd-reviewer, FR by FR). Sandbox mandatory everywhere (LLM code is untrusted): one
throwaway Docker container per step from local image `js2cpp-sandbox:1`; Docker approved
as a new dependency. Usage limits for a public site = Spec 003; deploy target an Oracle
Always Free ARM VM (rerun T10 checks there). Windows only via WSL2.
- Agents: sdd-coordinator, sdd-planner, sdd-implementer, sdd-reviewer; skills sdd, feature.

## Decisions (and why)

- Gradio only, single uv project: one process, no separate frontend to maintain.
- OpenAI-compatible endpoints for every provider: a new provider is one registry entry.
- Live model lists with no fallback: free model catalogs change often, stale lists mislead.
- App binds to 127.0.0.1 by default; code runs only in the Docker sandbox, no fallback:
one sandbox for macOS and Linux (nsjail is Linux-only, macOS `sandbox-exec` is deprecated).
- Spec 001: the app's main job is translating JS to C++ with a chosen model; compile & run
is the check that follows. Editors are the focus; the verdict is a quiet tinted strip.
- Specs stay small: about 10 FRs, never more than 15, at most 5 NFRs; exact values go in tables.
- Precise timing (in-process JS/C++ timers, startup excluded) was tried and dropped on
2026-11-04: too complex for the tool's goal. Node stays the JS runtime; no embedded engine.

## Learnings and mistakes to avoid

- Free OpenRouter models often return 429 (shared upstream limits); expected, not a bug.
- Sandbox: `docker run` exits 1 (not 125) when the daemon is down, and "No such image" errors
contain "daemon": detect setup failure by the wrapper's `.stdout` file missing. `sh` exports
`PWD`, so the wrapper unsets it. `timeout -s KILL` exits 137 like an OOM kill: use TERM + `-k 1`.
- `ruff format .` also reformats python blocks in specs and untouched tests: format only changed files.
- Gradio 6 sends `None` for unrendered textboxes: handlers must treat `None` as `""`.
- Gradio 6 takes `css`/`theme` in `launch()`, not `gr.Blocks()`.
- Fixed height: outputs use `lines == max_lines`; gr.Code also needs a scoped CSS height on `.cm-scroller` (Gradio re-measures line height after the first edit, 322px -> 418px).
- Pass system font stacks as plain strings to the theme, so no web fonts are fetched.
- In Gradio 6.31 `.then` does not run after a `gr.Error`: also attach cleanup with `.failure`.
- Don't stop dev servers with a broad `pkill`: stop them by their own PID.
- `.gradio-container` sizes to its content: set `width: 100%` with the max-width for a fixed width.
- Gradio's `/cancel` waits for the job to end; a generator stops only at its next yield.
- `extract_code` returns "" while an opening fence is incomplete: never overwrite shown code with it.

## Next steps

- Review and merge `feat/ui-layout-and-button-states` (user).
- Smoke-test each provider with a real key (Gemini URL still unverified).
- Auto-repair loop: send compile errors or output diffs back to the model, retry up to N.
