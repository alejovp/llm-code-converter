# Tasks 001 — UI layout and button states
Plan: `specs/001-ui-layout-and-button-states/plan.md`. Tests first in every code task.
Only `src/js2cpp/app.py` and `tests/test_app.py` change in code. No code comments.
Each code task ends with `uv run pytest` green and `uv run ruff check . && uv run ruff format .`
clean.

- [x] **T1. Control states: tests, then `is_blank`, `ControlStates`, `control_states`, `control_updates`.** FR-8, FR-11, NFR-3, NFR-5
  - Done when: `tests/test_app.py` loops over all 192 model × JS × C++ × busy combinations against the Control states table, checks `control_updates` returns 5 updates in `CONTROLS` order without `visible`, and these tests pass with the 21 existing ones.

- [x] **T2. Verdict: tests, then `Verdict`, `build_verdict`, `error_verdict`, `verdict_html`.** FR-7, FR-13, FR-14, NFR-4
  - Done when: tests with fake `runner.RunResult` values cover every Verdicts row, the precedence pairs, times format, 5-line JS detail, summary fallback, escaped markup, `data-outcome`/`j2c-verdict-<outcome>` marker, no `·` or emoji, and `verdict_html(None) == ""`; all pass.

- [x] **T3. Tokens, CSS, theme and launch options: tests, then `TOKENS`, `SANS_FONTS`, `MONO_FONTS`, `build_css`, `build_theme`, `launch_options`; `main()` uses `launch_options()`.** FR-1, FR-2, FR-3, FR-5, FR-6, NFR-1, NFR-2
  - Done when: tests compute every Verdict strip contrast row and the Convert label pair (7.22 and 6.21) from `TOKENS` at ≥ 4.5 and equal to the spec to 2 decimals, check the CSS holds every light and dark token, the content width fixed at min(1200px, viewport), the 479/480px media queries, and no `@import`, `url(`, `fonts.googleapis` or `·`, check fonts are plain strings and `launch_options()` carries `css`, `theme` and host 127.0.0.1; all pass.

- [x] **T4. Status texts and model loading: tests, then text constants, `models_status`, `example_code`, `start_loading`, `load_models`.** FR-7, FR-9, FR-10
  - Done when: tests with `list_models` monkeypatched show `start_loading` returns an empty model list, `Loading models…` and busy `loading` with every control disabled; `load_models` on success selects the first model, appends `<n> models available.`, busy `none`; on failure leaves no model, shows the provider warning unchanged, busy `none` with selectors unlocked; `example_code` returns `None` unless busy is `none`; all pass.

- [x] **T5. Convert and Stop handlers: tests, then `start_convert`, `convert`, `stop_convert`, `finish`.** FR-11, FR-12, FR-13
  - Done when: tests with the fake `openai` (via `sys.modules`, as in `tests/test_streaming.py`) show `start_convert` clears the verdict, sets `Converting…` and busy `converting` (Stop enabled only); `convert` yields streaming chunks that skip the status, with no control change, and a blank extraction never replaces C++ already shown; it ends with the done or no-code text plus busy `none`; on a provider error it yields `Conversion failed.` with restored controls and then raises `gr.Error`; `stop_convert` only records the stop request and disables Stop, busy stays `converting` until the job ends, and `finish_convert` then restores the controls and shows `Conversion stopped.`; all pass.

- [x] **T6. Compile & run handlers: tests, then `start_run`, `compile_and_run` (verdict HTML, unexpected-error verdict), `on_cpp_input`, `refresh_controls`.** FR-11, FR-13, FR-14
  - Done when: tests with `runner.run_js`/`run_cpp` monkeypatched show `start_run` clears verdict and both outputs, busy `running`, label `Running…`; `compile_and_run` returns verdict HTML with the right `data-outcome` for a match, a mismatch and a raising runner (warn, `Compile & run failed`); `on_cpp_input` clears the verdict and respects busy; all pass.

- [x] **T7. Layout in `build_ui`: smoke test, then the page tree from the plan (header row, status, editors 22 lines, example buttons, Options collapsed, action row, verdict `gr.HTML`, outputs 12 lines, `j2c-` classes, initial loading state).** FR-1, FR-2, FR-3, FR-4, FR-5, FR-6, FR-7
  - Done when: a smoke test with `list_models` monkeypatched to fail if called shows `build_ui()` returns a `gr.Blocks`, and the components appear in the Page order with the Fixed texts title and subtitle, Convert the only `primary` button and no `stop` variant; all tests pass.

- [x] **T8. Event wiring in `build_ui`: busy `gr.State("loading")`, load/provider chains, Convert and Compile & run chains with `queue=False` start steps and `trigger_mode="once"`, Stop with `cancels=`, `js_code.change`, `model.change`, `cpp_code.input`, example button clicks.** FR-8, FR-9, FR-10, FR-11, FR-12, FR-13
  - Done when: the smoke test still passes, `cpp_code.change` has no listener, the app starts with `PORT=7872 uv run js2cpp` without errors in the log, and the full suite plus ruff are clean.

- [x] **T9. Docs: AGENTS.md and MEMORY.md.** docs
  - Done when: the AGENTS.md `app.py` row mentions max width 1200px, fixed-height editors and outputs, buttons enabled only when usable, theme/css passed to `launch()`; both test counts in AGENTS.md match the number `uv run pytest` reports; MEMORY.md records spec 001 status, fixed height via `gr.Code(lines=max_lines)` plus a scoped CSS height on `.cm-scroller`, Gradio 6 takes css/theme in `launch()`, system fonts avoid web font fetches, and stays at about 50 lines.

- [x] **T10. Browser verification with Playwright, then clean up.** FR-1..FR-14, NFR-1, NFR-2
  - Done when, with `PORT=7872 uv run js2cpp` running in the background from the worktree, at 1440px and 390px (spot checks at 360, 479, 480 and 1920px), in light and dark (emulated `prefers-color-scheme`, plus `?__theme=dark` winning over a light preference):
    - the container is exactly min(1200px, viewport) and centered, and the page has no horizontal scroll at 390px and 360px;
    - wide layout shows header in one row, editors and outputs side by side, Convert and Stop left and Compile & run right; narrow layout stacks title, Provider, Model, editors and outputs, with the three buttons filling one row;
    - editors keep the same height (22 lines) after pasting 60 lines into each, outputs stay at 12 lines, and the editors are the two tallest blocks with Options collapsed;
    - button states match the Control states table at start (all disabled, `Loading models…`), after the model list loads, with empty JavaScript and with empty C++;
    - controls are restored after a `gr.Error` (for example an unconfigured provider key) and after Stop, and the streamed C++ stays after Stop;
    - Compile & run shows `Running…`, clears outputs and verdict, and ends with a strip whose `data-outcome` matches; a C++ edit clears it;
    - the enabled Convert has the token colors for each theme, the `.dark` class location is noted, at most three font sizes are computed on app text, and the network log has no font requests (`.woff`, `.woff2`, `fonts.googleapis`);
    - afterwards the screenshots and any `.playwright-mcp/` directory are deleted and the server is stopped.
