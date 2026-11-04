# MEMORY.md — js2cpp

Project memory across sessions. Maximum ~50 lines: summarize or remove anything that no
longer adds value.

## Current status

- v1 working: paste JS, pick a free LLM (provider + model), stream the C++ conversion.
- Compile & run: compiles the C++, runs both programs with the same stdin and reports
whether stdout matches.
- Providers: OpenRouter, Groq, Gemini, Ollama. 21 unit tests pass.
- SDD adopted: `docs/constitution.md` approved (6 principles). No specs yet.
- Agents: sdd-coordinator, sdd-planner, sdd-implementer, sdd-reviewer; skills sdd, feature.

## Decisions (and why)

- Gradio only, single uv project: one process, no separate frontend to maintain.
- OpenAI-compatible endpoints for every provider: a new provider is one registry entry.
- Live model lists with no fallback: free model catalogs change often, stale lists mislead.
- Code execution local-only by default (127.0.0.1): generated code is not sandboxed yet.
- Precise timing (in-process JS/C++ timers, startup excluded) was tried and dropped on
2026-11-04: too complex for the tool's goal. Node stays the JS runtime; no embedded engine.

## Learnings and mistakes to avoid

- Free OpenRouter models often return 429 (shared upstream limits); expected, not a bug.
- macOS slows the first launch of a new binary: run it once untimed before the timed run.
- Gradio 6 sends `None` for unrendered textboxes: handlers must treat `None` as `""`.

## Next steps

- Smoke-test each provider with a real key (Gemini URL still unverified).
- Auto-repair loop: send compile errors or output diffs back to the model, retry up to N.
