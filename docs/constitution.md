# Constitution — js2cpp
Non-negotiable principles. A change that breaks one is rejected, or this file is amended first.

1. **Simple stack.** One uv project, Python 3.12+, Gradio as the only UI. Any new runtime
   dependency or service needs explicit approval and a justification in the plan.
2. **Spec before code.** Every feature traces to an approved spec in `specs/NNN-name/`, or,
   for a small change, a user-approved `/feature` plan. Code does nothing the spec or plan
   doesn't state; changes flow spec → plan → tasks → code.
3. **Logic apart from the UI.** Only `app.py` imports `gradio`; core modules expose functions
   that can be called and tested without the UI.
4. **Tests with what's installed.** `uv run pytest` passes with the locked dev dependencies
   only: no network, no API keys, no new packages. Tests needing node or g++ skip if missing.
5. **User data stays protected.** API keys come only from `.env` or the host's secret
   environment variables and are never logged, shown or committed; user code goes only to the
   chosen provider; the app binds to 127.0.0.1 by default, and a public address is allowed only
   with usage limits (spec 003), plus the sandbox (spec 002) whenever Compile & run is enabled.
6. **English everywhere.** Code, identifiers, comments, docs, specs and UI text are in English.
