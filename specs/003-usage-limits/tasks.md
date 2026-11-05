# Tasks 003 — Usage limits
Plan: `specs/003-usage-limits/plan.md` (approved 2026-11-05). Tests first in every code task.
Code changes only in `src/js2cpp/limits.py` (new), `src/js2cpp/converter.py`,
`src/js2cpp/app.py`, `tests/test_limits.py` (new), `tests/test_streaming.py` and
`tests/test_app.py`; docs in T7. No code comments. Each code task ends with `uv run pytest`
green and `uv run ruff check . && uv run ruff format --check .` clean. No new test needs
network, keys or Docker.

- [x] **T1. Values and pure helpers: tests, then `limits.py` with the constants, `size_problem`, `is_public`, `public_mode`, `is_quota_error`, `quota_message`, `startup_summary`.** FR-1, FR-2, FR-8, FR-9
  - Done when: `tests/test_limits.py` covers each size cap at and one over the limit with the exact message (thousands separators), the loopback/public host cases from the plan, `public_mode` following `HOST`, a fake exception with `status_code=429` (and 500 → `False`), and the summary naming every value in the spec's limits table; all pass.

- [x] **T2. Counters: tests, then `HourlyLimiter`, `JobSlots`, the module instances with a lock, `admit` and `finish`.** FR-4, FR-5, FR-6, FR-7, NFR-1, NFR-4
  - Done when: tests with a fake clock show the 21st conversion and 61st run within an hour refused with the exact message and `m` rounded up, the window sliding, refusals not recorded, no hourly limit when not public, slots full at 24 and 22, `finish` and TTL freeing a slot, and the median of 1,000 `admit` calls under 5 ms; all pass.

- [x] **T3. Converter: tests, then `max_tokens` and `info` in `stream_conversion`.** FR-3
  - Done when: `tests/test_streaming.py` shows `max_tokens=8192` reaches the fake `create`, and a fake final chunk with `finish_reason="length"` leaves `info == {"finish_reason": "length"}`; existing streaming tests pass.

- [x] **T4. Start and finish steps: tests, then `start_convert` / `start_run` check sizes and `admit` and raise `gr.Error`; `finish_convert` / `finish` call `limits.finish`; the `request` parameter defaults to `None`.** FR-1, FR-2, FR-5, FR-6, FR-7
  - Done when: tests with a fake request (`client.host`, `session_hash`) show each refusal raises `gr.Error` with the spec's message and takes no slot, an accepted start returns today's outputs and takes one slot, the finish steps free it, and `request=None` is treated as visitor `local`; existing app tests pass.

- [x] **T5. Convert results: tests, then `convert` passes `max_tokens`/`info`, adds the reply-cut text, and maps a 429 to the quota message.** FR-3, FR-8
  - Done when: tests with `stream_conversion` monkeypatched show the final status gets the reply-cut text only when `finish_reason == "length"`, a raised fake 429 yields `Conversion failed.` and then `gr.Error` with the quota message naming the provider's label, and other errors are unchanged; all pass.

- [x] **T6. Wiring and startup: tests, then `concurrency_limit`/`concurrency_id` on the convert and run work events, `extra`/`stdin` added to the start-step inputs, and `main()` printing `startup_summary()` in public mode.** FR-4, FR-9
  - Done when: a test over `build_ui()`'s dependencies finds the convert work event with limit 4 and id `convert` and the run work event with limit 2 and id `run`; `main()` (launch monkeypatched) prints the summary with `HOST=0.0.0.0` and not with `127.0.0.1`; the app starts with `PORT=7874 uv run js2cpp` and a conversion over 20,000 characters shows the size message in the browser.

- [x] **T7. Docs: README section on public mode and the limits table (plus `FORWARDED_ALLOW_IPS` behind a proxy), `.env.example` note on `HOST`, `AGENTS.md` module map (`limits.py`), commands and test count.**
  - Done when: the README lists every value in the spec's limits table, says hourly limits apply only on a non-loopback `HOST`, and `AGENTS.md` describes `limits.py` and the start-step checks.

- [x] **T8. Completion check: with a fake clock and `HOST=127.0.0.1`, 25 conversions pass `admit`; with `HOST=0.0.0.0`, the 21st is refused.** Completion criteria
  - Done when: the test exists and passes, and its result is recorded below this list.

## Results (2026-11-05, macOS, Gradio 6.31)
- T8: `test_completion_criterion_local_vs_public` passes: with `HOST=127.0.0.1` none of 25
  conversions from one visitor is refused; with `HOST=0.0.0.0` the 21st is.
- T6 browser check (`PORT=7874 uv run js2cpp`, Playwright):
  - 20,001 characters of JavaScript + Convert → the page shows
    `JavaScript is too long: 20,001 characters, the limit is 20,000.`, and Convert stays
    enabled with Stop disabled.
  - An accepted Compile & run (`console.log(6 * 7)` vs a C++ equivalent) → `Outputs match`.
  - An earlier click ran one real conversion with `cohere/north-mini-code:free`, which
    confirmed the accepted conversion path end to end.
- Found in T6: with `queue=False`, Gradio showed the refusal only as a bare "Error" badge,
  even with `launch(show_error=True)`. The start steps are now queued with
  `concurrency_limit=None`, and the message shows as a toast. Recorded in plan.md Decisions.
- `request: gr.Request = None` is injected by Gradio despite `from __future__ import
  annotations` (checked with `gradio.helpers.special_args` on all four handlers).
- Test suite: 207 passed; `ruff check .` and `ruff format --check .` clean.

Validation round 1 (sdd-reviewer, 2026-11-05): direct API calls skipped the limits; spec
FR-10/FR-11 added and FR-8 widened, plan updated ("Validation round 1 changes").

- [x] **T9. Limits core: tests, then `Job` records in `JobSlots` (`claim`, `has_visitor`), `ONE_AT_A_TIME` in public `admit`, `limits.claim`, `NOT_STARTED`, `JOB_TTL` 900 s, code-`"429"` quota errors, singular minute.** FR-8, FR-10, FR-11
  - Done when: the new `tests/test_limits.py` cases from the plan pass with the existing ones.

- [x] **T10. Work steps enforce admission: tests, then `convert` and `compile_and_run` re-check sizes, `claim` before any provider or sandbox call, and release in `finally`; `api_visibility="private"` on the six convert/run events.** FR-1, FR-2, FR-10
  - Done when: the plan's app tests pass (no claim → `NOT_STARTED` and nothing called, oversized direct input refused, slot freed by the work step, private visibility), the existing app tests pass with an autouse claim, and in the browser a normal Compile & run gives `Outputs match` while `/gradio_api/info` lists neither `/convert` nor `/compile_and_run`.

- [x] **T11. Docs: README (one job at a time per visitor in public mode, direct API calls refused, `FORWARDED_ALLOW_IPS` default wording), AGENTS.md, MEMORY.md.**
  - Done when: README and AGENTS.md describe FR-10/FR-11 and `api_visibility="private"`.

Validation round 2 (sdd-reviewer, 2026-11-05): a dropped queued job locked its visitor out
for 15 minutes; FR-11 narrowed and FR-12 added, plan updated ("Validation round 2 changes").

- [x] **T12. Waiting jobs: tests, then `has_running`, `drop_waiting`, `release_waiting`, the replace rule in public `admit`, `page_closed`, `on_page_closed` wired with `demo.unload`.** FR-5, FR-11, FR-12
  - Done when: the plan's round-2 tests pass with the existing ones, and a live check with public mode and a full queue shows that a visitor whose waiting job's page was closed is admitted again at once.

- [x] **T13. Docs: README and AGENTS.md describe "running job" for one-at-a-time and the unload release.**
  - Done when: both mention that a newer start replaces a waiting job and that closing the page frees it.
- T12 live check (probe on 127.0.0.1:7877, public mode forced, running limit 1, fake 30 s
  model, two Playwright contexts with `X-Forwarded-For` 192.0.2.1 and .2):
  - A was admitted and running; B was admitted and waiting.
  - Closing B's context fired `demo.unload` with B's session, and B's waiting job was freed.
  - Closing A's later left A's running (claimed) job for the work step to release.
