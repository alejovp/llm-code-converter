# Plan 001 — UI layout and button states
Spec: `specs/001-ui-layout-and-button-states/spec.md` (approved).

## Scope and constraints
- Code changes: `src/js2cpp/app.py` only, plus a new `tests/test_app.py`.
- Unchanged: `providers.py`, `runner.py`, `converter.py`, `examples.py`, `pyproject.toml`,
  `uv.lock`. Only `app.py` imports `gradio`. No new runtime or dev dependency (NFR-2,
  constitution 1 and 4).
- No code comments (user rule). English everywhere (constitution 6).
- Gradio 6.31: `css` and `theme` go to `Blocks.launch()`, not `gr.Blocks(...)`.

## Files and responsibilities
| File | Change | Covers |
|---|---|---|
| `src/js2cpp/app.py` | Pure helpers (control states, verdict, status text, example pick, tokens, CSS, theme, launch options), thin Gradio wrappers, new layout and event wiring. | FR-1..FR-14, NFR-1, NFR-2 |
| `tests/test_app.py` | Unit tests for the pure helpers, handler tests with a fake `openai` and a monkeypatched `runner`, UI build smoke test, contrast and font checks. | NFR-1..NFR-5 |
| `AGENTS.md` | `app.py` row of the module map, test count. | docs |
| `MEMORY.md` | Status and Gradio learnings, kept to about 50 lines. | docs |

## Pure functions (in `app.py`, testable without a running UI)
```python
BUSY_STATES = ("none", "loading", "converting", "running")

def is_blank(text: str | None) -> bool

@dataclass(frozen=True)
class ControlStates:
    convert: bool
    stop: bool
    run: bool
    run_label: str
    selectors: bool
    examples: bool

def control_states(model: str | None, js_code: str | None, cpp_code: str | None,
                   busy: str | None) -> ControlStates

@dataclass(frozen=True)
class Verdict:
    outcome: str
    headline: str
    detail: str

def build_verdict(js_code: str, comp: runner.RunResult,
                  cpp_res: runner.RunResult | None,
                  js_res: runner.RunResult | None) -> Verdict

def error_verdict(message: str) -> Verdict

def verdict_html(verdict: Verdict | None) -> str

def models_status(status_text: str, models: list[str], warning: str | None) -> str

def example_code(name: str, busy: str | None) -> str | None

TOKENS: dict[str, tuple[str, str]]
SANS_FONTS: list[str]
MONO_FONTS: list[str]

def build_css(tokens: dict[str, tuple[str, str]]) -> str

def launch_options() -> dict
```
Thin Gradio wrappers (not pure, tested through their return values):
`control_updates(states) -> list` (the `gr.update(...)`s), `build_theme() -> gr.themes.Base`,
`start_loading`, `load_models`, `start_convert`, `convert`, `stop_convert`, `start_run`,
`compile_and_run`, `finish`, `refresh_controls`, `on_cpp_input`, `build_ui`, `main`.

### FR and NFR mapping of the helpers
| Helper | FR / NFR |
|---|---|
| `is_blank`, `control_states`, `control_updates` | FR-8, FR-11, NFR-3 |
| `build_verdict`, `error_verdict` | FR-7 (Verdicts table), FR-13, NFR-4 |
| `verdict_html` | FR-5 (outcome colors only here), FR-14, NFR-1, NFR-4 |
| `models_status` | FR-7, FR-10 |
| `example_code` | FR-8 (Examples row of Control states), US-7 |
| `TOKENS`, `build_css`, `build_theme`, `SANS_FONTS`, `MONO_FONTS` | FR-1..FR-6, NFR-1, NFR-2 |
| `launch_options` | FR-5, FR-6, NFR-2, constitution 5 (host default 127.0.0.1) |

## Algorithms (pseudocode)

### control_states (FR-8, Control states table)
```
busy = busy or "none"
idle = busy == "none"
convert   = not is_blank(model) and not is_blank(js_code) and idle
stop      = busy == "converting"
run       = not is_blank(cpp_code) and idle
run_label = "Running…" if busy == "running" else "Compile & run"
selectors = idle
examples  = idle
```
`is_blank(t)` is `t is None or t.strip() == ""`.
`control_updates(s)` returns, in this fixed order (the `CONTROLS` output list):
`convert_btn: gr.update(interactive=s.convert)`, `stop_btn: gr.update(interactive=s.stop)`,
`run_btn: gr.update(interactive=s.run, value=s.run_label)`,
`provider: gr.update(interactive=s.selectors)`, `model: gr.update(interactive=s.selectors)`.
It never sets `visible`, so a hidden Compile & run stays hidden (edge case: execution
disabled).

### build_verdict (Verdicts table, first match wins)
```
if cpp_res is None:                      -> differ, "C++ didn't compile", "See the compiler output. Paste the error into Extra instructions and convert again, or try another model."
if js_res is None:                       -> warn,   "Couldn't run the JavaScript to compare", "The JavaScript editor is empty."
if not js_res.ok:                        -> warn,   same headline, first 5 lines of js_res.stderr.strip(), or js_res.summary() if stderr is blank
if not cpp_res.ok:                       -> differ, "C++ compiled but crashed or failed", "See the C++ output."
if runner.outputs_match(js, cpp stdout): -> agree,  "Outputs match", f"JS {js_res.seconds:.3f}s, C++ {cpp_res.seconds:.3f}s, compile {comp.seconds:.1f}s"
else                                     -> differ, "Outputs differ", "Compare the two output panels below."
error_verdict(msg)                       -> warn,   "Compile & run failed", msg
```
`js_res is None` happens exactly when the JavaScript is blank (the caller skips `run_js`
then, as today). Setup failures (no compiler, no node) keep falling into rows 1 and 3 as
today (out of scope).

### verdict_html (FR-14, NFR-4)
```
if verdict is None: return ""
o = verdict.outcome
return f'<div class="j2c-verdict j2c-verdict-{o}" data-outcome="{o}">'
       f'<p class="j2c-verdict-headline">{html.escape(verdict.headline)}</p>'
       f'<p class="j2c-verdict-detail">{html.escape(verdict.detail)}</p></div>'
```
CSS gives the strip its tint background, a 3px left edge in the outcome color, a bold
headline in the headline color (agree, differ, warn-text), detail in ink with
`white-space: pre-wrap` so the 5 error lines keep their breaks. The outcome marker
(`data-outcome` and the `j2c-verdict-<outcome>` class) is not visible; only the headline
and detail are.

### models_status (FR-10)
```
if warning: return f"{status_text}\n\n_{warning}_"
return f"{status_text} {len(models)} models available."
```
Provider status text and warning are passed through unchanged.

### example_code
```
return EXAMPLES[name] if (busy or "none") == "none" else None
```
The wrapper turns `None` into `gr.update()` so a click while busy leaves the JavaScript
untouched.

### Event flows (FR-9..FR-13)
Busy lives in `busy = gr.State("loading")`. Every step that changes busy also outputs
`CONTROLS`, so control state never depends on a change event firing.

```
initial render: busy="loading", status "Loading models…", model empty, all CONTROLS disabled
demo.load            -> load_models
provider.change      -> start_loading (queue=False) .then(load_models)
  start_loading(js, cpp)            -> model=Dropdown(choices=[], value=None), status "Loading models…", busy "loading", CONTROLS
  load_models(provider, js, cpp)    -> models, warning = list_models(provider)
                                       model=Dropdown(choices=models, value=models[0] or None)
                                       status=models_status(...), busy "none",
                                       CONTROLS from control_states(models[0] or None, js, cpp, "none")

convert_btn.click    -> start_convert (queue=False, trigger_mode="once")
                        .then(convert)  [conv_event]
                        .then(finish)
  start_convert(model, js, cpp)     -> busy "converting", stop_requested False, verdict "", status "Converting…", CONTROLS
  convert(provider, model, js, std, temperature, extra)
      yields (cpp, <no-op for status, busy and CONTROLS>) per chunk; "Converting…" is set
      only by start_convert, so a chunk landing after Stop cannot overwrite "Conversion stopped."
      on end: (cpp, done-or-no-code text, busy "none", CONTROLS from (model, js, cpp, "none"))
      on exception: yield (cpp so far, "Conversion failed.", busy "none", CONTROLS ...) then raise gr.Error(str(exc))
  finish_convert(model, js, cpp, stop_requested)
                                    -> status "Conversion stopped." if stop_requested else unchanged,
                                       stop_requested False, busy "none", CONTROLS from live values
                                       (attached with .then and .failure; runs when the job really ends)
stop_btn.click       -> stop_convert (queue=False, cancels=[conv_event])
  stop_convert()                    -> stop_requested True, Stop disabled; busy stays "converting"
                                       (cpp_code is not an output, so the streamed C++ stays)
refresh_controls / on_cpp_input also take stop_requested and keep Stop disabled while it is True.

run_btn.click        -> start_run (queue=False, trigger_mode="once")
                        .then(compile_and_run)
                        .then(finish)
  start_run(model, js, cpp)         -> busy "running", verdict "", js_out "", cpp_out "", CONTROLS (label "Running…")
  compile_and_run(js, cpp, std, stdin)
      guards as today (execution disabled, blank C++) raise gr.Error (unreachable from the UI)
      try: run as today, verdict_html(build_verdict(...)), js_out, cpp_out
      except Exception as exc: verdict_html(error_verdict(str(exc))), "", ""

js_code.change       -> refresh_controls(model, js, cpp, busy)      (covers Example loads)
model.change         -> refresh_controls(model, js, cpp, busy)
cpp_code.input       -> on_cpp_input(model, js, cpp, busy) -> verdict "", CONTROLS
example button i     -> click(example_code wrapper, [busy], [js_code], queue=False)
```
`cpp_code.change` is not listened to, so streamed chunks never trigger a recompute.
Status text constants: `LOADING = "Loading models…"`, `CONVERTING = "Converting…"`,
`DONE = "Done with `{model}`. Hit Compile & run to verify it."`, `NO_CODE`, `STOPPED`,
`FAILED`, exactly as in the Fixed texts table (FR-7).

## Interface (page tree, FR-1..FR-6)
```
Blocks (title unchanged: "JS → C++ converter")
  Row .j2c-header
    Column .j2c-title: Markdown "# JavaScript → C++" + "Pick a free model, convert, then run both programs to check they agree."
    Dropdown provider (label "Provider", interactive=False at start)
    Dropdown model    (label "Model",    interactive=False at start)
  Markdown status (value "Loading models…")
  Row .j2c-editors
    Column min_width=0: Code js_code  (javascript, lines=22, max_lines=22, .j2c-js)
    Column min_width=0: Code cpp_code (cpp,        lines=22, max_lines=22, .j2c-cpp)
  Row .j2c-examples: Markdown "Examples" + one Button(size="sm", variant="secondary") per EXAMPLES key
  Accordion "Options" (open=False): std, temperature, extra, stdin (unchanged)
  Row .j2c-actions
    Button "Convert"        variant="primary",   scale=0, interactive=False
    Button "Stop"           variant="secondary", scale=0, interactive=False
    Button "Compile & run"  variant="secondary", scale=0, interactive=False, visible=execution_allowed(), .j2c-run
  HTML verdict (value "", .j2c-verdict-area, container=False, padding=False if available)
  Row .j2c-outputs
    Column min_width=0: Textbox js_out  ("JavaScript output", lines=12, max_lines=12, .j2c-js)
    Column min_width=0: Textbox cpp_out ("C++ output",        lines=12, max_lines=12, .j2c-cpp)
  State busy = "loading"
```
CSS (`build_css(TOKENS)`), all selectors scoped by `j2c-` classes:
- Tokens: `:root { --j2c-<token>: <light> }` and `.dark { --j2c-<token>: <dark> }`.
  The element carrying `.dark` is confirmed in T10; the selector is a bare class so it
  works on `body` or the app root.
- `.gradio-container { width: 100% !important; max-width: 1200px !important; margin: 0 auto !important; }` and
  `min-width: 0` on flex children, so long lines scroll inside editors and panels and the
  page never scrolls sideways (FR-1).
- `@media (min-width: 480px)`: header, editors and outputs rows `flex-wrap: nowrap`;
  action row: buttons sized to labels, `.j2c-run { margin-left: auto }` (FR-2).
- `@media (max-width: 479px)`: header, editors and outputs rows `flex-direction: column`
  with full-width children; action buttons `flex: 1 1 0` so the three fill the row (FR-3).
- `.j2c-js` / `.j2c-cpp`: `border-left: 3px solid var(--j2c-js|cpp)` (FR-5).
- Verdict strip rules from `verdict_html`; `.j2c-verdict-area:not(:has(.j2c-verdict))
  { display: none !important; }` so an empty area renders nothing and leaves no gap (FR-14).
  The class sits on Gradio's wrapper, which is never `:empty`.
- `.j2c-editors .cm-scroller { line-height: 1.4; height, min-height and max-height:
  EDITOR_HEIGHT !important }` with `EDITOR_HEIGHT = calc(22 * 1.4 * 13px + 10px)` (22 lines
  at the code size and CodeMirror's 1.4 line height, plus the 5px+5px content padding),
  so the editors keep one height from the first render (FR-4, US-2).
- Font sizes: title `h1` gets the title size; code (`.cm-editor`, output textareas) gets
  the code size; everything else inherits the body size (FR-6). Only the `h1` and
  `.j2c-verdict-headline` are bold among app-owned text.

Theme (`build_theme()`): `gr.themes.Base(primary_hue="blue", secondary_hue="slate",
neutral_hue="slate", text_size=<gr.themes.Size with every step = body size>,
font=SANS_FONTS, font_mono=MONO_FONTS).set(...)` with light and `_dark` values from
`TOKENS`: `body_background_fill` = paper, `body_text_color` = ink,
`border_color_primary` = line, `button_primary_background_fill` (and `_hover`) = cpp,
`button_primary_text_color` = Convert text, `button_primary_border_color` = cpp.
`SANS_FONTS = ["system-ui", "-apple-system", "Segoe UI", "Roboto", "Helvetica Neue", "Arial",
"sans-serif"]`, `MONO_FONTS = ["ui-monospace", "SFMono-Regular", "Menlo", "Consolas",
"monospace"]`, plain strings only (no `GoogleFont`, no `LocalFont`), so no font file is
requested (NFR-2).

`launch_options()` returns `{"server_name": HOST or "127.0.0.1", "server_port": PORT or
7860, "css": build_css(TOKENS), "theme": build_theme()}`; `main()` calls
`build_ui().queue().launch(**launch_options())`.

## Review notes addressed
1. **Disabled look.** Gradio's default disabled style is kept: reduced opacity and a
   `not-allowed` cursor. A disabled Convert is the same cpp-blue fill and label at reduced
   opacity (a faded blue button), still recognisable as the primary action; disabled
   secondary buttons fade the same way. WCAG contrast does not apply to disabled controls.
2. **Convert label contrast.** `test_convert_label_contrast` computes the WCAG ratio from
   `TOKENS`: white on #00599C = 7.22:1 (light), #15181C on #4A9FE0 = 6.21:1 (dark), both
   ≥ 4.5. T10 also reads the computed `color` and `background-color` of the enabled Convert
   in both themes and checks they match those tokens.
3. **Outcome marker.** `data-outcome="agree|differ|warn"` plus class
   `j2c-verdict-<outcome>` on the strip root; tests assert on them; nothing else is shown
   beyond headline and detail.
4. **Editors as main focus.** Editors are 22 lines, outputs 12, Options collapsed on
   first load. T10 measures `getBoundingClientRect().height` of every block in the page
   and checks the two editors are the tallest, at 1440px and 390px, before and after
   pasting 60 lines.

## Decisions (with the rejected alternative)
| Decision | Rejected alternative | Why |
|---|---|---|
| Fixed heights via `gr.Code(lines=22, max_lines=22)` and `gr.Textbox(lines=12, max_lines=12)`. | CSS `height` on editor internals. | Uses supported parameters; CSS on CodeMirror/textarea internals breaks with Gradio DOM changes and line-height differences. |
| Fix round after T10: editors also get a scoped CSS height on `.j2c-editors .cm-scroller` (the fallback above), keeping `lines=max_lines=22`. | Rely on `lines=max_lines` alone. | Gradio sets an inline `min/max-height` of line height × 23 and re-measures the line height after the first content change (14px at mount, 18.19px later), so the editor went from 322px to 418.3px and the action row moved 97px. `!important` overrides the inline style. |
| Fix round after T10: per-chunk `convert` yields skip the status; only `start_convert` sets "Converting…". | Yield "Converting…" with every chunk. | A chunk already in flight when Stop runs reset the status to "Converting…" after "Conversion stopped." (1 in 7 Stops in T10), against FR-12. |
| Fix round after T10: hide the empty verdict area with `:not(:has(.j2c-verdict))`. | `:empty`, or toggling `visible` from every handler that sets the verdict. | `:empty` never matched (the class is on Gradio's wrapper, leaving a 20px block plus a 16px gap); `:has()` needs no handler changes. |
| Fix round after T10: `contain: inline-size` on the `j2c-js`/`j2c-cpp` blocks in `.j2c-editors` and `.j2c-outputs`. | `width: 100%` on `.gradio-container`, or `min-width: 0`/`overflow: hidden` on ancestors. | `.gradio-container` is shrink-to-fit, so the default example's longest editor line set its min-content width (420.8px at 390px, FR-1); containment drops that contribution and long lines scroll inside the editor, while `width: 100%` would widen the 1440px layout from 966.5px to 1200px. Validation fix round 2 later adopted `width: 100%` by user decision, fixing the width at min(1200px, viewport). |
| One pure `control_states()` plus a thin `control_updates()` wrapper. | Per-handler ad hoc `gr.update(interactive=...)`. | One rule from the Control states table, exhaustively testable (NFR-3) without Gradio running. |
| Busy tracked in `gr.State` and output by every step that changes it, together with all controls. | Infer busy from button interactivity or from change events alone. | State is readable server-side; outputting controls with each transition removes ordering races with change events. |
| Click → `start_*` (queue=False, trigger_mode="once") → work → `finish`. | Disabling the button inside the long-running handler. | The quick step disables controls before the queue picks up the job, so a second click cannot start a second action (FR-11). |
| `convert` yields the restored state before raising `gr.Error`, and `finish` is attached with both `.then` and `.failure` and recomputes from live values; Stop restores controls itself. | Rely only on `.then` after an error, or catch and swallow the error. | A cancelled event may skip its `.then`, and in Gradio 6.31 `.then` does not run after `gr.Error`; restoring on every path does not depend on that. Swallowing would lose today's red error toast (FR-12). |
| Validation fix round 1: Stop only records `stop_requested = gr.State(False)` and disables Stop; busy stays `converting` until the cancelled job really ends, when `finish_convert` (on `.then` and `.failure`) sets "Conversion stopped.", resets the flag and restores the controls; `start_convert` also resets the flag. | Stop sets busy `none` and restores the controls at once (previous design). | Gradio's `/cancel` waits for the task, which a sync generator only leaves at its next yield (up to ~60s of silent reasoning); confirmed in Gradio 6.31 that `finish` fires only then, not at the click. Re-enabling Convert earlier let a click start no conversion and left "Converting…" with busy `none`. Stop touches no other control, so if its reply lands after `finish` nothing stays locked. |
| Validation fix round 1: `build_verdict(comp, cpp_res, js_res)` drops the unused `js_code`; row 2 stays decided by `js_res is None` (the caller skips `run_js` for blank JavaScript). Streaming skips in `convert` are counted from the controls list instead of `range(7)`. | Decide row 2 from `js_code`. | One source of truth for row 2; same Verdicts precedence; the skip count cannot drift from the outputs. |
| Validation fix round 2: fixed content width with `.gradio-container { width: 100% !important; max-width: 1200px !important; margin: 0 auto !important; }` (FR-1). | A container sized by its content (966.5px wide at 1440px). | The content-sized container grew up to 1200px with long status or verdict text and shifted the layout, against FR-1. |
| Validation fix round 2: streaming guard for empty extractions in `convert`. A blank extraction mid-stream never replaces C++ already shown (yields `gr.skip()` for `cpp_code`); the first yield still clears the editor; the final yield uses the final extraction, and an empty result there gives the "no code" ending; on a stream error the code last shown is kept (FR-12). | Change `extract_code` in `converter.py`. | `extract_code` returns "" while an opening fence is incomplete, which blanked the editor mid-stream; `converter.py` is out of scope. |
| `compile_and_run` catches unexpected exceptions into the warn verdict. | Raise `gr.Error`. | Spec's last Verdicts row requires a verdict, and controls are restored by `finish`. |
| Verdict as `gr.HTML` from `verdict_html` with `html.escape`. | `gr.Markdown` verdict. | Markdown would interpret markup in compiler or JS error output; HTML allows the hidden `data-outcome` marker (FR-14). |
| Examples as one small secondary button per example with a busy-aware handler. | Keep `gr.Examples`. | `gr.Examples` writes into the editor with no hook to ignore clicks while busy (Control states table); buttons also sit naturally under the editors. |
| Breakpoints in CSS media queries on `j2c-` rows, columns `min_width=0`. | Gradio's automatic column wrapping by `min_width`. | Automatic wrapping happens at a width set by min widths, not at exactly 480px; FR-2 and FR-3 need the exact breakpoint. |
| Theme and CSS passed to `launch()` via `launch_options()`. | Pass them to `gr.Blocks(...)`. | Gradio 6 ignores/deprecates them there; `launch_options()` is also testable. |
| System font stacks as plain strings. | Gradio default fonts (`LocalFont`/`GoogleFont`). | Those request font files (NFR-2). |
| Text size via one `gr.themes.Size` with every step equal to the body size. | Override each theme size variable one by one. | Collapses every framework size to body in one place, so only title, body and code sizes remain (FR-6). |
| Control-state test loops over all 192 combinations in one test. | `pytest.mark.parametrize` over the product. | Same coverage (NFR-3) without inflating the reported test count by 192. |

## Known limitations (accepted by the user)
- **Stop delay.** With reasoning models, Stop only takes effect once the model emits
  content, because `converter.py` yields only on content (about 58s observed with
  qwen3.5:4b). The UI stays consistent and locked until the cancelled job ends. No time
  limit is added and `converter.py` is not changed.
- **Truncation just above 480px.** Between 480px and the width where they fit, the
  Provider and Model values are truncated, because the header stays on one row from 480px
  up (FR-2).

## Gradio facts to confirm while implementing (fallback in brackets)
- `trigger_mode="once"` on `.click` [rely on the disabled button and the queue's default
  concurrency limit of 1].
- `gr.HTML(container=False, padding=False)` [drop `padding`, zero it in CSS].
- `gr.themes.Size(...)` constructor [set the theme's `*_text_size` variables via `.set`].
- A value yielded right before `raise gr.Error` is applied, and `.then` runs after an error
  [the yield-before-raise path already restores controls]; checked in T10.
- Which element carries `.dark` (checked in T10).

Confirmed (Gradio 6.31): `trigger_mode="once"` works; `gr.HTML(padding=False, container=False)`
exists; `gr.themes.Size` takes the size steps; `.dark` goes on `body`; `.then` does not run
after `gr.Error`, so `finish` is also attached via `.failure`. No fallback was needed.

## Test strategy
Command: `uv run pytest` (all tests, no network, no keys) and
`uv run ruff check . && uv run ruff format .`. New file `tests/test_app.py`:
- **Control states (NFR-3, FR-8):** one test loops over model {None, "", "gpt-x"} × JS
  {None, "", "  \n", "x"} × C++ {None, "", "  \n", "x"} × busy {"none", "loading",
  "converting", "running"} and compares with an oracle written from the table; plus
  `control_updates` returns 5 updates in `CONTROLS` order and never sets `visible`.
- **Verdicts (NFR-4, FR-7, FR-13, FR-14):** fake `runner.RunResult` values (no node, no
  g++) for every row; precedence pairs (row 1 over 2, 2 over 4, 3 over 4, 4 over 5); times
  format `JS 0.123s, C++ 0.004s, compile 1.2s`; JS stderr of 8 lines gives 5; empty stderr
  gives `summary()`; `<b>&` in detail appears escaped; no `·` and no emoji in any output;
  `data-outcome` and class per outcome; `verdict_html(None) == ""`.
- **Handlers (FR-9..FR-13):** `convert` with the fake `openai` from `tests/test_streaming.py`
  (via `sys.modules`): statuses `Converting…`, done text, no-code text, and on error the
  failure yield then `gr.Error`; `compile_and_run` with `runner.run_js`/`run_cpp`
  monkeypatched (including one that raises, giving the warn verdict); `load_models` with
  `list_models` monkeypatched for success and failure; `start_*`, `stop_convert`,
  `finish`, `on_cpp_input` return the expected busy, texts and interactivity;
  `example_code` returns `None` while busy.
- **Theme and fonts (NFR-1, NFR-2, FR-5, FR-6):** WCAG ratio helper in the test computes
  every Verdict strip contrast table row and the Convert label pair from `TOKENS` (≥ 4.5,
  equal to the spec's values to 2 decimals); `build_css(TOKENS)` contains every token
  value for both themes, no `@import`, no `url(`, no `fonts.googleapis`, no `·`;
  `SANS_FONTS`/`MONO_FONTS` are plain strings; `launch_options()` has `css`, `theme`,
  `server_name == "127.0.0.1"` by default.
- **Smoke (NFR-4):** `build_ui()` returns a `gr.Blocks` with `list_models` monkeypatched to
  fail if called (no network at build time).
- **Browser check (completion criteria, T10):** Playwright against
  `PORT=7872 uv run js2cpp` at 1440px and 390px (plus spot checks at 360, 479, 480, 1920),
  light and dark via emulated `prefers-color-scheme`, as listed in tasks.md.
- Existing 21 tests stay green (NFR-5).
