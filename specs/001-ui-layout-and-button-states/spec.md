# Spec 001 — UI layout and button states
Status: approved

## Context and objective
js2cpp is a local developer tool whose main job is to translate JavaScript to C++ with a
model the user picks. Compile & run, which runs both programs and compares their outputs,
is the check that follows the translation. The current page works against that goal:
- At 1920px the content spans the full width, the action buttons stretch into ~600px slabs
  and Stop is a loud red button that competes with everything else.
- Editors and output panels grow with their content, so the action row and the verdict move.
- Convert, Stop and Compile & run are always enabled, so the user can click actions that
  cannot work or start a second action on top of a running one.
- At 390px Provider and Model stay side by side and their values are truncated.
- Nothing changes while Compile & run is working, so it looks frozen.
- Examples sit at the bottom of the page, far from the JavaScript editor they fill.

Objective: a calm, bounded layout where the JavaScript and C++ editors are the main focus,
Convert is the only primary action, the verdict reads as a clear but quiet check result,
every button is enabled only when its action can succeed, and where the page stays
usable from phone width to a wide desktop. Only the screen changes; conversion, code
extraction, model listing and execution behave exactly as today.

## Users
- A developer running the tool locally to convert JavaScript to C++ with a free model and
  check that both programs print the same output.

## User stories
- US-1. As a developer, I want the page bounded and centered with small buttons so that my
  eyes go to the JavaScript I am translating and the C++ the model produces.
- US-2. As a developer, I want editors and outputs at a fixed height so that the action row
  and the verdict stay in place whatever the code length.
- US-3. As a developer, I want each button enabled only when its action can run so that I
  cannot start an action that will fail or overlap another one.
- US-4. As a developer, I want visible feedback while Compile & run works so that I know the
  app is not frozen.
- US-5. As a developer, I want each Compile & run to end in one clear check result, tinted
  by its outcome without drawing attention away from the code, so that I can tell whether
  the translation agrees, differs, or could not be compared.
- US-6. As a developer on a narrow window, I want selectors and buttons that fit the width
  so that nothing is truncated and the page does not scroll sideways.
- US-7. As a developer, I want the examples right under the editors so that loading one is
  next to where its code appears.

## Definitions
- **UI layer**: the single module that builds the screen, including the pure helper
  functions inside it, which can be tested without the UI framework running.
- **Wide layout**: applies when the viewport is 480px wide or more. **Narrow layout**:
  applies from 360px to 479px. Viewports below 360px are not supported.
- **Blank**: a text value that is missing, empty, or only whitespace. A model is
  **selected** when the model value is not blank.
- **Busy state**: exactly one of `none`, `loading` (a model list is being fetched),
  `converting` (a conversion is streaming), `running` (Compile & run is in progress).
- **Dark theme**: applies when the page is opened with an explicit dark-theme setting, or,
  with no explicit setting, when the browser or OS prefers a dark color scheme. An explicit
  setting always wins. The light theme applies otherwise.
- **App-styled element**: an element whose look this app defines. Notifications drawn by
  the UI framework (such as its red error toast) are not app-styled.
- **UI-owned text**: text written by the UI layer: title, subtitle, status-line messages
  for conversion and model loading, the model-count suffix, the Compile & run label while
  running, and verdict text. Provider status text (the provider label, its key or locality
  message, and the "Couldn't list models" warning) is not UI-owned and stays unchanged.
- **Bold**: emphasised text in the status line and the verdict, plus headings. Button
  labels and component labels supplied by the UI framework don't count.
- **Verdict outcome**: one of `agree`, `differ`, `warn`.

### Page order (top to bottom)
Header (title, subtitle, Provider, Model) · status line · JavaScript and C++ editors ·
Examples · Options (collapsed on first load) · action row (Convert, Stop, Compile & run) ·
verdict strip · JavaScript and C++ output panels.

### Color tokens (light / dark)
| Token | Light | Dark | Use |
|---|---|---|---|
| js | #F7DF1E | #F7DF1E | 3px left edge of JavaScript editor and output |
| cpp | #00599C | #4A9FE0 | 3px left edge of C++ editor and output; Convert fill |
| ink | #1E2329 | #E6E9ED | body text |
| paper | #F6F7F9 | #15181C | page background |
| line | #D5DAE1 | #2E343B | borders of app-styled elements |
| agree | #1F7A45 | #4CC38A | agree strip left edge and headline |
| differ | #B3261E | #F2786D | differ strip left edge and headline |
| warn | #B26A00 | #F0B357 | warn strip left edge |
| warn-text | #8A5200 | #F0B357 | warn strip headline (light #B26A00 fails 4.5:1 on its tint) |
| agree-tint | #E9F2EC | #1D322C | agree strip background |
| differ-tint | #F7E9E8 | #362628 | differ strip background |
| warn-tint | #F7F0E6 | #362F25 | warn strip background |
| Convert text | #FFFFFF | #15181C | label on the Convert button |

Verdict strip text: the headline uses the outcome's headline color (agree, differ or
warn-text); the detail uses ink. Tints are about 10% of the outcome color over white
(light) and 15% over paper (dark).

### Verdict strip contrast (WCAG 2.x relative luminance, (L1 + 0.05) / (L2 + 0.05))
| Theme | Outcome | Tint (L) | Headline color (L) | Headline ratio | Detail ink (L) | Detail ratio |
|---|---|---|---|---|---|---|
| Light | agree | #E9F2EC (0.869) | #1F7A45 (0.146) | 4.68:1 | #1E2329 (0.016) | 13.84:1 |
| Light | differ | #F7E9E8 (0.839) | #B3261E (0.111) | 5.53:1 | #1E2329 (0.016) | 13.39:1 |
| Light | warn | #F7F0E6 (0.878) | #8A5200 (0.114) | 5.65:1 | #1E2329 (0.016) | 13.98:1 |
| Dark | agree | #1D322C (0.027) | #4CC38A (0.424) | 6.14:1 | #E6E9ED (0.812) | 11.16:1 |
| Dark | differ | #362628 (0.023) | #F2786D (0.334) | 5.25:1 | #E6E9ED (0.812) | 11.77:1 |
| Dark | warn | #362F25 (0.030) | #F0B357 (0.515) | 7.10:1 | #E6E9ED (0.812) | 10.84:1 |

For reference, the base light warn #B26A00 on #F7F0E6 gives 3.75:1, which is why
warn-text exists.

### Fixed texts
| Where | Text |
|---|---|
| Title (heading) | JavaScript → C++ |
| Subtitle | Pick a free model, convert, then run both programs to check they agree. |
| Subtitle, Compile & run unavailable | Pick a free model and convert JavaScript to modern C++. |
| Status, loading | Loading models… |
| Status, model-count suffix | <n> models available. |
| Status, converting | Converting… |
| Status, done | Done with `<model>`. Hit Compile & run to verify it. (model in inline code, no bold) |
| Status, done, Compile & run unavailable | Done with `<model>`. |
| Status, no code | The model returned no code. Try another model. |
| Status, stopped | Conversion stopped. |
| Status, failed | Conversion failed. |
| Compile & run label while running | Running… |

All other labels keep their current text.

### Verdicts (in order of precedence; the first matching row wins)
| # | Condition | Outcome | Headline | Detail |
|---|---|---|---|---|
| 1 | C++ did not compile | differ | C++ didn't compile | See the compiler output. Paste the error into Extra instructions and convert again, or try another model. |
| 2 | JavaScript blank | warn | Couldn't run the JavaScript to compare | The JavaScript editor is empty. |
| 3 | JavaScript threw, exited non-zero or timed out | warn | Couldn't run the JavaScript to compare | First 5 lines of the JavaScript error output, or its run summary when the error output is empty |
| 4 | C++ crashed or failed at run time | differ | C++ compiled but crashed or failed | See the C++ output. |
| 5 | Outputs match | agree | Outputs match | JS <t>s, C++ <t>s, compile <t>s (JS and C++ to 3 decimals, compile to 1) |
| 6 | Otherwise | differ | Outputs differ | Compare the two output panels below. |
| — | Unexpected error during Compile & run | warn | Compile & run failed | The error message |

### Control states
| Control | Enabled / behavior |
|---|---|
| Convert | enabled only when a model is selected AND the JavaScript is not blank AND busy is `none` |
| Stop | enabled only while busy is `converting` |
| Compile & run | enabled only when the C++ is not blank AND busy is `none`; labelled "Running…" while busy is `running`, "Compile & run" otherwise |
| Provider, Model | locked while busy is not `none` |
| Examples | clicks ignored while busy is not `none` |

## Functional requirements
- FR-1: THE SYSTEM SHALL arrange the page in the Page order, fix its content width at
  min(1200px, viewport width) centered horizontally whatever the content (long status or
  verdict text never changes the width or shifts the action row), and never let the page itself scroll
  horizontally at a supported width; editors and output panels MAY scroll long lines
  inside themselves.
- FR-2: WHILE the wide layout applies, THE SYSTEM SHALL show the header on one row (title
  and subtitle left, Provider and Model right), the editors side by side and the output
  panels side by side (JavaScript left), and the action buttons sized to their labels with
  Convert and Stop at the left end and Compile & run at the right end.
- FR-3: WHILE the narrow layout applies, THE SYSTEM SHALL stack the title above Provider
  above Model, each selector at full content width, stack the editors and the output
  panels (JavaScript first), and keep the three action buttons in one row that together
  fill the full content width.
- FR-4: THE SYSTEM SHALL keep each editor at a fixed height of 22 lines and each output
  panel at 12 lines whatever the amount of content, with scrolling inside them.
- FR-5: THE SYSTEM SHALL make the JavaScript and C++ editors the main focus of the page
  (they are its tallest elements), style app-styled elements with the Color tokens table
  in the active theme, use the agree, differ and warn colors and their tints and text
  variants only in the verdict strip, render Convert as the only primary button, keep
  every other control in a quiet secondary style, and render no button in a red or "stop"
  style.
- FR-6: THE SYSTEM SHALL render text with the operating system's default sans-serif font
  and code with its default monospace font, use at most three font sizes (title, body,
  code), and use bold only for the title heading and the verdict headline, leaving the
  provider label's existing bold untouched.
- FR-7: THE SYSTEM SHALL show UI-owned text exactly as in the Fixed texts and Verdicts
  tables, in sentence case, with no middle dot (·) and no emoji.
- FR-8: WHEN the selected model, the JavaScript, the C++ or the busy state changes, THE
  SYSTEM SHALL set every control as in the Control states table; loading an Example counts
  as a JavaScript change.
- FR-9: WHEN the page first renders or the user selects a different provider, THE SYSTEM
  SHALL enter the `loading` busy state with an empty model list, no model selected and
  "Loading models…" in the status line, until the model list request ends.
- FR-10: WHEN a model list request ends, THE SYSTEM SHALL return to the `none` busy state
  and show the provider status text in the status line; on success it SHALL fill the model
  list, select the first model and append the model-count suffix; on failure it SHALL
  leave no model selected and show the provider's warning as today.
- FR-11: WHEN Convert or Compile & run is clicked, THE SYSTEM SHALL start exactly one
  conversion or run even if the button is clicked again; WHEN either ends by any path
  (success, error or Stop), THE SYSTEM SHALL return to the `none` busy state and set the
  controls against the content present at that moment.
- FR-12: WHILE converting and when a conversion ends, THE SYSTEM SHALL show the matching
  status text from the Fixed texts table; after Stop it SHALL keep the C++ streamed before
  the stop, and after an error it SHALL also show the error as today.
- FR-13: WHEN Compile & run starts, THE SYSTEM SHALL clear both output panels (they clear
  at no other time) and the verdict; WHEN it ends, THE SYSTEM SHALL show the verdict from
  the Verdicts table, describing the code as it was when the run started; WHEN a
  conversion starts or the user edits the C++, THE SYSTEM SHALL clear the verdict.
- FR-14: THE SYSTEM SHALL show a verdict as a tinted strip with its outcome's tint as the
  background and a 3px left edge in its outcome color, holding a body-size bold headline
  in the outcome's headline color and a body-size detail in ink shown literally (markup
  characters are displayed as typed), with an outcome marker that automated tests can
  identify; WHILE there is no verdict, THE SYSTEM SHALL render nothing in the verdict area.

## Non-functional requirements
- NFR-1: The verdict headline and detail SHALL each have a contrast ratio of at least
  4.5:1 (WCAG AA, WCAG 2.x relative-luminance formula) against their strip's tint, for
  every outcome in both themes, as listed in the Verdict strip contrast table.
- NFR-2: The page SHALL make no web font requests, and the change SHALL add no runtime
  dependency and no external service.
- NFR-3: Automated tests SHALL check the Control states table for every combination of:
  model missing, blank or selected; JavaScript missing, empty, whitespace-only or
  non-empty; C++ missing, empty, whitespace-only or non-empty; each busy state.
- NFR-4: Automated tests SHALL check verdict rendering for every row of the Verdicts table
  (precedence, outcome marker, literal markup, no middle dot, times format, 5-line detail
  limit) and the empty render with no verdict; a required smoke test SHALL check that the
  user interface builds without error.
- NFR-5: All tests SHALL run with no network and no API keys, and the existing tests SHALL
  keep passing.

## Edge cases
- Model list fails on first load or after a provider switch: Convert stays disabled until
  a list loads; the selectors unlock so the user can pick another provider.
- Example clicked while busy: ignored; the JavaScript stays unchanged.
- User edits the C++ during a conversion: streamed chunks overwrite the edit (accepted);
  Compile & run stays disabled until the conversion ends.
- User edits the C++ during a run: the verdict that arrives describes the code at run
  start and is cleared at the next C++ edit.
- Code execution disabled by configuration (or the sandbox unavailable): Compile & run, the
  stdin box, the verdict strip and the outputs row are hidden, and the subtitle and done status
  use their "Compile & run unavailable" texts; the rest of the spec applies to the other controls.
- A red error notification from the UI framework is not a verdict color and does not break
  FR-5.

## Out of scope
- Auto-repair loop, new providers, sandboxed execution.
- Any change to conversion, code extraction, model listing or execution logic, including
  behavior when no compiler or no JavaScript runtime is installed (stays as today).
- Provider status text and the content of the examples.
- Localization and the browser tab title.
- Viewports narrower than 360px.

## Completion criteria
- Every FR holds when checked by hand in a browser at 360px, 479px, 480px and 1920px
  viewport widths, in light and dark themes.
- With 60 lines of code in each editor, editors and output panels keep the same height as
  with 1 line.
- The tests of NFR-3 and NFR-4 exist and pass with the project's test command, together
  with the existing tests, with no network or keys.
- The browser's network log shows no web font requests.

## Open questions
None.
