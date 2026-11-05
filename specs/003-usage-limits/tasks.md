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

- [ ] **T7. Docs: README section on public mode and the limits table (plus `FORWARDED_ALLOW_IPS` behind a proxy), `.env.example` note on `HOST`, `AGENTS.md` module map (`limits.py`), commands and test count.**
  - Done when: the README lists every value in the spec's limits table, says hourly limits apply only on a non-loopback `HOST`, and `AGENTS.md` describes `limits.py` and the start-step checks.

- [ ] **T8. Completion check: with a fake clock and `HOST=127.0.0.1`, 25 conversions pass `admit`; with `HOST=0.0.0.0`, the 21st is refused.** Completion criteria
  - Done when: the test exists and passes, and its result is recorded below this list.
