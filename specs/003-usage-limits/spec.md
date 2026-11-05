# Spec 003 — Usage limits
Status: implemented

## Context and objective
js2cpp is going to be hosted publicly. Every conversion uses the operator's free provider
keys, which have shared daily and per-minute quotas, and every Compile & run uses the
server's CPU and memory (Spec 002 bounds one run, not how many). Without limits, a few
heavy visitors, a script, or one huge input can use up the quota or saturate the server,
and everyone else gets errors.

Objective: keep the public site usable and the operator's free quota fair, with the fewest
rules that achieve it: size caps on what is sent, a cap on the model reply, a cap on how
many jobs run and wait at once, hourly limits per visitor on a public server, and a clear
message when the provider's free quota is used up. Visitors do not enter their own keys.

## Users
- A visitor of the public site who converts JavaScript and runs Compile & run.
- The operator who owns the provider keys and the server.
- A developer running the tool locally.

## User stories
- US-1. As the operator, I want each visitor limited per hour so that one visitor cannot use
  up the shared free quota.
- US-2. As the operator, I want a cap on concurrent and waiting jobs so that the server stays
  responsive under load.
- US-3. As the operator, I want oversized inputs and replies refused so that one request
  cannot use a large share of the quota or the server.
- US-4. As a visitor, I want a clear message saying why my request was refused and when I can
  try again, so that I am not left with a raw error.
- US-5. As a local developer, I want no hourly limits on my own machine.

## Definitions
- **Public mode**: on when the app listens on any address other than a loopback address
  (127.0.0.1, ::1, localhost); off otherwise. There is no separate setting.
- **Visitor**: one client IP address. Behind a reverse proxy on the same machine, the
  address the proxy forwards is used; forwarded addresses from anywhere else are ignored.
- **Action**: a conversion (Convert) or a Compile & run.

Limits (proposed values):

| Limit | Value | Applies |
|---|---|---|
| JavaScript size | 20,000 characters | always |
| Extra instructions size | 1,000 characters | always |
| C++ size for Compile & run | 100,000 characters | always |
| stdin size | 65,536 characters | always |
| Model reply length | 8,192 tokens | always |
| Conversions running at once, all visitors | 4 | always |
| Compile & run running at once, all visitors | 2 | always |
| Jobs waiting per action, all visitors | 20 | always |
| Conversions per visitor | 20 per rolling hour | public mode |
| Compile & run per visitor | 60 per rolling hour | public mode |

Messages:

| Case | Message |
|---|---|
| Input too large | `<Field> is too long: <n> characters, the limit is <max>.` |
| Reply cut at the length limit | `The reply hit the length limit, so the code may be incomplete.` |
| Queue full | `The site is busy. Try again in a minute.` |
| Hourly limit reached | `You've reached <n> <conversions or runs> this hour. Try again in <m> minutes.` (`1 minute` when `<m>` is 1) |
| One job at a time | `You already have a <conversion or run> in progress. Wait for it to finish.` |
| Not started from the page | `This request was not started from the page. Reload the page and try again.` |
| Provider quota used up | `The free quota for <provider> is used up for now. Try another model or provider, or try again later.` |

## Functional requirements
- FR-1: IF the JavaScript or extra instructions exceed their size limit, THEN THE SYSTEM
  SHALL refuse the conversion with the input-too-large message and not contact the provider.
- FR-2: IF the JavaScript, C++ or stdin exceed their size limit, THEN THE SYSTEM SHALL refuse
  Compile & run with the input-too-large message and not run anything.
- FR-3: THE SYSTEM SHALL ask the provider for at most the model reply length, and IF the
  provider reports the reply was cut at that length, THEN THE SYSTEM SHALL keep the code
  shown and add the reply-cut message to the status.
- FR-4: THE SYSTEM SHALL run at most the "running at once" number of each action across all
  visitors; further requests wait and start in arrival order.
- FR-5: IF the jobs waiting for an action reach the waiting limit, THEN THE SYSTEM SHALL
  refuse a new request for that action at once with the queue-full message.
- FR-6: WHILE public mode is on, THE SYSTEM SHALL refuse an action once the visitor has
  started the per-visitor number of that action in the last 60 minutes, with the
  hourly-limit message, where `<m>` is the minutes until the oldest counted one is an hour
  old, rounded up.
- FR-7: THE SYSTEM SHALL count an action against the visitor only when it starts; refused
  requests are not counted, and a conversion stopped with Stop still counts.
- FR-8: IF the provider answers with a rate-limit or quota error (HTTP 429, or a 429 error
  code sent inside the reply stream), THEN THE SYSTEM SHALL show the provider-quota message
  instead of the provider's raw error.
- FR-9: WHEN the app starts in public mode, THE SYSTEM SHALL print the active limits once.
- FR-10: THE SYSTEM SHALL reach the provider or the sandbox only for a job that passed FR-1,
  FR-2, FR-5 and FR-6 and was counted under FR-7, and run each such job once, however the
  request arrives (the page or a direct API call); IF a request skips those checks, THEN THE
  SYSTEM SHALL refuse it with the not-started-from-the-page message.
- FR-11: WHILE public mode is on, THE SYSTEM SHALL refuse a new action while the same visitor
  has a job of that action already running, with the one-job-at-a-time message; a new start
  from a visitor whose job of that action is still waiting replaces that waiting job.
- FR-12: WHEN a visitor closes or reloads the page, THE SYSTEM SHALL stop counting that
  page's waiting jobs toward the waiting limit and FR-11.

## Non-functional requirements
- NFR-1: Checking the limits adds at most 5 ms to a request, measured as the median of
  1,000 checks.
- NFR-2: No new Python runtime dependency.
- NFR-3: `uv run pytest` passes without network, keys or Docker for the new tests.
- NFR-4: Per-visitor counts may reset when the app restarts; this is accepted.

## Edge cases
- Several tabs or devices behind the same IP (home or office network) share one visitor's
  limits; accepted.
- A request with a forged forwarded-address header that does not come from the local proxy
  is counted under its real connection address.
- Loading the model list (page load, provider switch) is not an action and is never limited.
- The limit is reached while a job is waiting: the waiting job still runs; only new requests
  are refused.
- A provider error other than 429 is shown as today.
- A visitor reloads while their conversion waits in a full queue: the reload frees the waiting
  job, and their next Convert is admitted (not refused as "in progress").
- A script calls the work endpoint directly, or calls it twice after one admitted start:
  refused with the not-started-from-the-page message, and nothing reaches the provider.

## Out of scope
- Visitors entering their own API keys (decided against on 2026-11-05).
- Login, accounts, CAPTCHA.
- Counts that survive a restart or are shared between several app processes.
- Per-provider or daily budgets.
- Making the values configurable.
- Deployment: server, HTTPS, reverse proxy setup.

## Completion criteria
- Every FR is verified by a test that needs no network, keys or Docker.
- Locally (loopback), 25 conversions in an hour are not refused; with a public address,
  the 21st conversion in an hour from one visitor is refused with the hourly-limit message.

## Decisions
- 2026-11-05 (validation round 2): FR-11 narrowed to running jobs (a newer start replaces a
  waiting one) and FR-12 added, after the reviewer showed that a queued job dropped by a
  closed tab kept its slot and locked its visitor out for 15 minutes.
- 2026-11-05 (validation round 1): FR-10 and FR-11 added after the reviewer showed that
  direct API calls skipped every limit but FR-4, and that start-only calls could hold job
  slots; FR-8 also covers a 429 sent inside the stream; "1 minute" singular.
- 2026-11-05: the limits table is approved as written; public mode turns on automatically
  for a non-loopback address; constitution principle 5 amended to allow a public address
  only with the sandbox (Spec 002) and these usage limits.
