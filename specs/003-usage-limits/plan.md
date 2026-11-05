# Plan 003 — Usage limits
Spec: `specs/003-usage-limits/spec.md` (approved 2026-11-05).

## Approach in one paragraph
A new UI-free module `limits.py` holds the limit values, the messages and three small pieces
of state: per-visitor hourly counters, a per-action count of accepted jobs (running plus
waiting), and the public-mode test. `app.py` calls it in the two start steps, which already
run immediately (`queue=False`) before the queued work step: if a check fails, the start step
raises `gr.Error` with the spec's message, so the work step never runs and nothing reaches
the provider or the sandbox. Gradio's own per-event `concurrency_limit` caps how many jobs run
at once; our counter caps running plus waiting, because Gradio's queue `max_size` is global and
rejects with its own text. The finish steps release the job. `converter.py` asks for at most
8,192 reply tokens and reports the provider's `finish_reason`, and a 429 from the provider
becomes the quota message.

## Files and responsibilities
| File | Change | FRs |
|---|---|---|
| `src/js2cpp/limits.py` | New. Values, messages, `size_problem`, `HourlyLimiter`, `JobSlots`, `is_public`, `public_mode`, `is_quota_error`, `quota_message`, `startup_summary`. No Gradio import (principle 3). | FR-1, FR-2, FR-4…FR-9 |
| `src/js2cpp/converter.py` | `stream_conversion` gains `max_tokens=8192` (passed to the API) and `info: dict | None` that receives `finish_reason`. | FR-3 |
| `src/js2cpp/app.py` | Start steps check limits and take a job slot; work steps get `concurrency_limit`/`concurrency_id`; finish steps release the slot; `convert` adds the reply-cut text and maps 429 to the quota message; `main()` prints the limits in public mode. | FR-1…FR-9 |
| `tests/test_limits.py` | New: every function in `limits.py`. | all |
| `tests/test_app.py`, `tests/test_streaming.py` | Start/finish step changes, reply-cut status, quota message, `max_tokens`/`finish_reason`. | FR-1…FR-9 |
| `README.md`, `AGENTS.md`, `.env.example` | Public mode, the limits, `HOST`/`FORWARDED_ALLOW_IPS` notes. | — |

## limits.py
```python
MAX_CHARS = {"JavaScript": 20_000, "Extra instructions": 1_000, "C++": 100_000, "stdin": 65_536}
MAX_REPLY_TOKENS = 8_192
RUNNING = {"convert": 4, "run": 2}
WAITING = 20
PER_HOUR = {"convert": 20, "run": 60}
NOUN = {"convert": "conversions", "run": "runs"}
WINDOW = 3600.0
JOB_TTL = {"convert": 600.0, "run": 300.0}
```
Pure functions:
- `size_problem(fields: dict[str, str]) -> str | None`: the first field over its
  `MAX_CHARS` → `"<Field> is too long: <n> characters, the limit is <max>."` with `n` and
  `max` formatted with thousands separators (FR-1, FR-2).
- `is_public(host: str) -> bool`: `False` for `localhost` or any address where
  `ipaddress.ip_address(host).is_loopback`; `True` otherwise, including `0.0.0.0` and names.
- `public_mode() -> bool`: `is_public(os.getenv("HOST", "127.0.0.1"))`, the same value
  `launch_options()` binds to.
- `is_quota_error(exc) -> bool`: `getattr(exc, "status_code", None) == 429` (the OpenAI SDK's
  `RateLimitError` carries it; checked by attribute so `openai` stays a lazy import) (FR-8).
- `quota_message(provider_label) -> str` (FR-8).
- `startup_summary() -> str`: one line per limit for FR-9, e.g.
  `Public mode: 20 conversions and 60 runs per visitor per hour; 4 conversions and 2 runs at once, 20 waiting each; ...`.

State, each with an injectable clock for tests:
- `HourlyLimiter(limit, noun)`: `dict[visitor, deque[float]]`.
  `check(visitor, now) -> str | None`: drop stamps older than `WINDOW`; if `len >= limit`
  return `"You've reached <limit> <noun> this hour. Try again in <m> minutes."` with
  `m = ceil((oldest + WINDOW - now) / 60)`, at least 1. `record(visitor, now)` appends.
  Empty deques are deleted so memory stays bounded by active visitors (FR-6, FR-7).
- `JobSlots(capacity, ttl)`: `dict[key, started_at]`; `acquire(key, now) -> bool` first drops
  entries older than `ttl` (a job whose finish step never ran, e.g. a closed tab), then
  refuses when `len >= capacity`; `release(key)` removes it. Capacity = `RUNNING + WAITING`
  (24 conversions, 22 runs) (FR-4, FR-5).
- `CONVERT_LIMITER`, `RUN_LIMITER`, `CONVERT_SLOTS`, `RUN_SLOTS`: module-level instances,
  guarded by one `threading.Lock` (Gradio runs handlers in threads).
- `admit(action, visitor, session, now) -> str | None`: the order is size (done by the
  caller), hourly limit (only in public mode), job slot; it returns the refusal message, or
  records the hour stamp and takes the slot and returns `None`. Refused requests record
  nothing (FR-7). `finish(action, session)` releases the slot.

## Algorithm in the app
```
start_convert(model, js, cpp, extra, request):
    msg = size_problem({"JavaScript": js, "Extra instructions": extra})
          or admit("convert", visitor(request), session(request), time.time())
    if msg: raise gr.Error(msg)            # chain stops; UI unchanged
    return <today's outputs>

start_run(model, js, cpp, stdin, request):
    msg = size_problem({"JavaScript": js, "C++": cpp, "stdin": stdin})
          or admit("run", ...)
    if msg: raise gr.Error(msg)
    return <today's outputs>

finish_convert(..., request) / finish(..., request):
    limits.finish(action, session(request)); <today's outputs>
```
- `visitor(request)` = `request.client.host`, or `"local"` when `request` is `None`.
  Uvicorn already replaces it with the `X-Forwarded-For` address only when the connection
  comes from an address in `FORWARDED_ALLOW_IPS` (default `127.0.0.1`), which is the spec's
  "local proxy only" rule; the app reads no forwarding header itself.
- `session(request)` = `request.session_hash`; each tab runs at most one action at a time
  (the busy state), so it identifies the job.
- Work steps: `.success(convert, …, concurrency_limit=4, concurrency_id="convert")` and
  `.success(compile_and_run, …, concurrency_limit=2, concurrency_id="run")` instead of
  `.then`: the event config marks `.then` as running whatever the start step's outcome
  (`trigger_only_on_success: false`), while `.success` states "only after an accepted start"
  explicitly; a refused start stops the chain, and the finish steps (attached to the work
  step) never run. Values
  read from `limits.RUNNING` (FR-4). Gradio serves waiting jobs in arrival order.
- `convert`: passes `max_tokens=MAX_REPLY_TOKENS` and `info={}`; after the stream, when
  `info.get("finish_reason") == "length"` the final status is the done or no-code text plus
  `"\n\n_The reply hit the length limit, so the code may be incomplete._"` (FR-3). In the
  `except` branch, `is_quota_error(exc)` swaps the message for
  `quota_message(get_provider(provider_id).label)` (FR-8).
- `main()`: when `public_mode()`, print `startup_summary()` before launch (FR-9).

## converter.py
- `stream_conversion(..., max_tokens=MAX_REPLY_TOKENS, info=None)`: `max_tokens` goes into
  `create(...)`; for each chunk, `choices[0].finish_reason` (if set) is stored in `info`.
  `converter.py` imports the value from `limits.py` (both are core modules).

## Decisions (with the rejected alternative)
| Decision | Rejected | Why |
|---|---|---|
| Checks in the start steps, refusing with `gr.Error` | Checks inside the work functions | A refused request must not reach the provider or the sandbox; attaching the work step with `.success` makes "only after an accepted start" explicit in the event config. |
| Start steps queued with `concurrency_limit=None` (was `queue=False` in Spec 001) | Keep `queue=False`; `launch(show_error=True)` | Found in T6's browser check: Gradio 6.31 shows a `gr.Error` from a `queue=False` step only as a generic "Error" badge, even with `show_error=True`; a queued step shows the message as a toast. No concurrency limit keeps the cheap start step from waiting behind others; the cost is one queue round trip before the busy state appears. |
| Gradio `concurrency_limit` for running jobs + our `JobSlots` for running + waiting | `queue(max_size=…)` | `max_size` is global across all events and rejects with Gradio's own text; the spec wants 20 waiting per action and its own message. |
| Slots keyed by `session_hash` with a TTL | A token in a new `gr.State` | No new state or outputs; one job per tab is already guaranteed by the busy state. The TTL frees a slot whose finish step never ran. |
| `request.client.host` with uvicorn's `FORWARDED_ALLOW_IPS` | Parsing `X-Forwarded-For` in the app | Uvicorn already trusts the header only from allowed proxies (default 127.0.0.1); parsing it again would add a spoofing risk. |
| In-memory counters | A file or database | NFR-4 accepts a reset on restart; no new dependency (NFR-2). |
| 429 detected by `status_code` attribute | `isinstance(exc, openai.RateLimitError)` | Keeps `openai` a lazy import and the check testable with a fake exception. |

## Test strategy (`uv run pytest`, no network, keys or Docker)
- `test_limits.py`:
  - `size_problem` at, and one over, each cap; message format.
  - `is_public`: 127.0.0.1, 127.0.0.2, ::1 and localhost are not public; 0.0.0.0, 10.0.0.5 and example.org are.
  - `HourlyLimiter`: the 21st check within the hour is refused, with `m` computed from a fake clock; the window slides; refusals are not recorded.
  - `JobSlots`: capacity 24 and 22, release, TTL expiry.
  - `admit`: order and no recording on refusal; no hourly limit when not public.
  - `is_quota_error`, `quota_message`, `startup_summary`.
  - NFR-1: median of 1,000 `admit` calls under 5 ms.
- `test_streaming.py`: `max_tokens=8192` reaches `create`; a fake chunk with `finish_reason="length"` fills `info`.
- `test_app.py`:
  - `start_convert`/`start_run` raise `gr.Error` with the size, hourly and busy messages (fake `request`).
  - The finish steps release the slot.
  - `convert` adds the reply-cut text and maps a fake 429 to the quota message.
  - `main()` prints the summary only when `HOST` is public.
  - The work events carry `concurrency_limit` 4/2 (read from the built Blocks' dependencies).
- Completion criterion: locally 25 conversions pass `admit`; with `HOST=0.0.0.0`, the 21st is refused.

## Constitution
- Principle 5 amended 2026-11-05: public address only with Specs 002 and 003.
- Principle 3: `limits.py` has no Gradio import.
- Principle 1 / NFR-2: no new dependency.

## Validation round 1 changes (FR-8, FR-10, FR-11)
The reviewer showed that Gradio exposes every chained step as an API endpoint, so a script
could call `/convert` or `/compile_and_run` directly and skip every check but FR-4, and that
`/start_convert` alone could hold job slots until their TTL.

- `JobSlots` stores `key -> Job(visitor, started_at, claimed)`.
  - `acquire(key, visitor, now)` refuses when full.
  - `claim(key, now) -> bool` is true once per admitted, unexpired, unclaimed job and marks
    it claimed.
  - `has_visitor(visitor, now)` tells whether a visitor holds an unfinished job.
  - `release(key)` as before.
- `admit(...)`: in public mode, before the hourly check, a visitor that already holds a job
  of that action gets `ONE_AT_A_TIME[action]` (FR-11). Locally there is no such check, so
  several tabs keep working.
- `limits.claim(action, session, now) -> bool` (FR-10).
- Work steps: `convert` and `compile_and_run` get `request: gr.Request = None`.
  - Inside their `try`, first `size_problem(...)` again, then `limits.claim(...)`; on failure
    they refuse with the size message or `NOT_STARTED` (FR-10). Either way nothing reaches the
    provider or the sandbox.
  - A `finally` calls `limits.finish(action, session)`, so a job frees its slot even when the
    client never calls the finish step. The finish steps keep their release, which is
    idempotent.
- All six convert/run events (start, work, finish) get `api_visibility="private"`, so Gradio
  doesn't publish or serve them as API endpoints. This is defence in depth; the server-side
  claim is what enforces FR-10.
- `JOB_TTL` becomes 900 s for both actions, so a job still waiting in a full queue (20 jobs
  behind 4 conversions of up to 120 s, or behind 2 runs of up to 70 s) doesn't expire before
  it starts.
- `is_quota_error`: also true when `str(getattr(exc, "code", "")) == "429"`, which is how the
  openai SDK reports an error sent inside an already-open stream (FR-8).
- The hourly message says `1 minute` when `m == 1`.

| Decision | Rejected | Why |
|---|---|---|
| Claim in the work step, server side | Only `api_visibility="private"` | Gradio's own guide says hidden is not disabled; a client mimicking the page can still send the event. The claim makes the limits hold whatever the client does. |
| One unfinished job per visitor and action, public mode only | Releasing unclaimed slots sooner | It stops one IP from filling the queue with start-only calls, and it costs a real visitor nothing (the page already runs one action at a time). |
| Release in the work step's `finally` | Only in the finish step | A direct client may never call the finish step. |

Tests:
- `claim` is true once, false for an unknown, expired or already claimed key.
- `admit` returns `ONE_AT_A_TIME` in public mode and not locally.
- `convert` and `compile_and_run` without a claim raise `gr.Error` with `NOT_STARTED`, and the
  fake provider or runner is not called.
- Oversized input sent straight to the work step is refused.
- The work step frees the slot (also when `convert` is closed early).
- Every convert/run event has `api_visibility == "private"`.
- A code-`"429"` error maps to the quota message, and the singular minute.
- In the browser: a normal Compile & run still works, and `/gradio_api/info` no longer lists
  `/convert` or `/compile_and_run`.

## Validation round 2 changes (FR-11, FR-12)
The reviewer reproduced it live: a conversion waiting in a full queue was dropped by Gradio
when its tab closed, so no `finally` or finish step ran. Its slot was held for `JOB_TTL`
(900 s), and the visitor's next start was refused as "in progress".

- `admit` in public mode: the visitor is refused with `ONE_AT_A_TIME` only when they hold a
  **claimed** (running) job of the action. Unclaimed (waiting) jobs of that visitor are
  released first, so the new start replaces them (FR-11). If the old page later reaches its
  work step, its claim fails and it gets `NOT_STARTED`. That's the expected cost of "newest
  wins", and it also ends a script's self-lockout (round-2 observation 1).
- `JobSlots.has_running(visitor, now)` replaces `has_visitor`. `JobSlots.drop_waiting(visitor)`
  and `release_waiting(key)` free unclaimed jobs only.
- `limits.page_closed(session)`: `release_waiting` for both actions. It is wired with
  `demo.unload(on_page_closed)`, where `on_page_closed(request: gr.Request = None)` takes the
  session from the request (FR-12). It frees only waiting jobs: a running job finishes and
  frees its slot in the work step's `finally`.
- Round-2 observation 2 (a client calling its own finish step to free a running slot) is
  accepted. It needs the session hash, it only affects that client's own visitor, and the
  hourly limit still counts every start.

| Decision | Rejected | Why |
|---|---|---|
| Newer start replaces the visitor's waiting job | Shorter TTL for waiting jobs | Any TTL short enough to stop the lockout would also expire honest jobs waiting in a full queue; replacing needs no timing. |
| `demo.unload` frees the page's waiting jobs | Waiting for the TTL | A dropped job would otherwise fill one of the 20 waiting places for 15 minutes (FR-5). |

Tests:
- `admit` replaces a waiting job of the same visitor, and refuses while their job is claimed.
- `page_closed` frees waiting jobs but not running ones.
- `on_page_closed` uses the request's session.
- The unload event is wired.
- In the browser: closing a page that holds a waiting job frees its slot.
