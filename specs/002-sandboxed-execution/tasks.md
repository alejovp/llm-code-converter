# Tasks 002 — Sandboxed execution
Plan: `specs/002-sandboxed-execution/plan.md` (approved 2026-11-05). Tests first in every code
task. Code changes only in `sandbox/Dockerfile`, `src/js2cpp/runner.py`, `src/js2cpp/app.py`,
`tests/test_runner.py` and `tests/test_app.py`; docs in T9. No code comments. Each code task
ends with `uv run pytest` green and `uv run ruff check . && uv run ruff format .` clean.
`needs_sandbox` tests run only when Docker is running and `js2cpp-sandbox:1` is built.

- [x] **T1. Sandbox image: `sandbox/Dockerfile` (`debian:trixie-slim`, apt `g++` and `nodejs`, `WORKDIR /work`, no extra `ENV`).** FR-4, NFR-2
  - Done when: `docker build -t js2cpp-sandbox:1 sandbox/` succeeds on this Mac (arm64), and `docker run --rm js2cpp-sandbox:1 sh -c 'g++ --version; node --version; env -i true && echo ok'` prints g++ 14.x, Node 20.x or later and `ok`.

- [x] **T2. Limits and command builders: tests, then `SANDBOX_IMAGE`, `BUILD_HINT`, `Limits`, `JS_LIMITS`, `COMPILE_LIMITS`, `RUN_LIMITS`, `docker_args`, `inner_command`.** FR-2, FR-3, FR-4, FR-5, FR-6, FR-7
  - Done when: tests check, for each `Limits`, every flag and value in the plan's `docker_args` block, that the only `-v` is `<workdir>:/work`, that `--privileged`, `--network host` and `-e` never appear, and that `inner_command` starts with `env -i` plus exactly `PATH`, `HOME=/work`, `LANG=C.UTF-8` and contains `timeout -s TERM -k 1 <wall>`; all pass.

- [x] **T3. Limit reporting: tests, then `limit_from_returncode`, `RunResult.limit` and the new `summary()` text.** FR-8
  - Done when: tests cover every row of the plan's exit-code table, 0, 1 and 139 → `None`, and `summary()` with a limit returns `<stage> stopped by the sandbox: <limit> limit after <s>s` while without one it is unchanged; all pass.

- [x] **T4. Sandbox check: tests, then `sandbox_problem_from` and cached `sandbox_problem`.** FR-9
  - Done when: tests cover the three messages of the plan's table and `None` on success, and show `sandbox_problem` runs `docker image inspect js2cpp-sandbox:1` once across two calls (`subprocess.run` monkeypatched, cache cleared per test); all pass.

- [x] **T5. `_exec` through Docker: tests with `subprocess.run` monkeypatched, then the new `_exec`.** FR-1, FR-10, FR-11
  - Done when: tests show exit 125 and `FileNotFoundError` give a `setup` result with Docker's message; `TimeoutExpired` calls `docker kill js2cpp-<hex>` and gives `The sandbox did not respond.`; a normal exit reads `.stdout`/`.stderr` from the work dir clipped at `MAX_OUTPUT`, takes `seconds` from `.ns` (falling back to wall time) and sets `limit` from the exit code; all pass.

- [x] **T6. `run_js` and `run_cpp` on the sandbox; remove `find_cxx`, `find_js_runtime`, the `CXX` lookup and the warm-up run; the C++ run gets its own dir holding only `main`.** FR-1, FR-4, FR-11
  - Done when: the existing behavior tests (JS run, compile + run, compile error, timeout, stdin, fast stdin run under 0.1 s) are marked `needs_sandbox` instead of `needs_cxx`/`needs_js` and pass against the real image, a new test shows the run step's `/work` lists only `main`, and the full suite passes.

- [x] **T7. Hostile program tests (`needs_sandbox`), one per row of the plan's list.** FR-2, FR-3, FR-4, FR-5, FR-6, FR-7, FR-8
  - Done when: tests pass for: no API key in any readable `/proc/*/environ` and no app process visible; `.env`, `/Users` and `/home` unreadable; sockets to `1.1.1.1:53` and the host fail; fork bomb gives a process error and the next run still works; 4 GiB allocation → `memory`; endless loop → `time`; endless printing → `file size` or `time` with output clipped; `#include "/etc/passwd"` shows only container content; `#include` of the app's `.env` path → "No such file"; `id -u` is not 0 and `CapEff` is 0. Any fix found goes into runner code under this task.

- [x] **T8. App: tests, then the `Sandbox unavailable` rule in `build_verdict`, Compile & run visible only when `sandbox_problem()` is `None`, startup message in `main()`; existing app tests patch `sandbox_problem`.** FR-9, FR-10
  - Done when: tests show a `setup` result in any of compile, JS or C++ gives `warn` / `Sandbox unavailable` with its message, other verdicts unchanged; `build_ui` hides the button when `sandbox_problem` returns a message and shows it when `None`; `main()` prints `Compile & run is disabled: <message>` (launch monkeypatched); no app test calls Docker; all pass.

- [x] **T9. Docs: README requirements and security note (Docker + `docker build -t js2cpp-sandbox:1 sandbox/`), `.env.example` comment on `JS2CPP_ALLOW_EXEC`, `AGENTS.md` module map, commands and test count.** NFR-5
  - Done when: README Quick start lists exactly one install (Docker) and one setup command for Compile & run, no doc mentions `CXX`, `bun`, the warm-up run or host `g++`/`node` as requirements, the README says Windows users run js2cpp inside WSL2 with Docker Desktop's WSL integration, and `AGENTS.md` matches the new runner.

- [x] **T10. Manual checks on this Mac: NFR-1 timing (median of 10 hello-world runs per step, sandbox vs plain `g++`/`node`), UI examples in the running app give the same verdict as before, app with Docker stopped shows the startup message and no Compile & run.** NFR-1, FR-9, completion criteria
  - Done when: results are recorded below this list with numbers; the Oracle VM run of the same checks is recorded later, in the deployment work.

Validation round 1 (sdd-reviewer, 2026-11-05) found two blocking issues in FR-8/FR-11 and
three small FR-9/FR-10 gaps; the plan was corrected and these tasks fix them.

- [x] **T11. Limit detection from evidence: tests, then the wrapper writes `.rc` and `.events` with builtins, `parse_events`, `limit_for` (replaces `limit_from_returncode`), generic `sandbox` summary, setup only when neither `.stdout` nor `.rc` exists.** FR-8, FR-10, FR-11
  - Done when: unit tests cover every row of the plan's `limit_for` table and finished exits 124/137/152/153 → `None`; `needs_sandbox` tests show `process.exit(124)`, `process.exit(137)` and C++ `return 153;` report `failed (exit N)` with no limit, 100 node worker threads report `processes`, a node heap blow-up reports `memory`, and a program that deletes `.stdout` is not a setup error; the existing limit tests still pass.

- [x] **T12. Setup messages: tests, then `--pull never` in `docker_args`, the `permission denied` message in `sandbox_problem_from`, and a README line for Linux docker-group membership.** FR-9, FR-10, NFR-5
  - Done when: `docker_args` tests assert `--pull never` right before the image, `sandbox_problem_from` returns the docker-group message for a `permission denied` error, and the README Quick start mentions the docker group on Linux.

Validation round 2 (sdd-reviewer, 2026-11-05) found a stderr flood reported as `time`.

- [x] **T13. File-size stops via stderr and a stricter heap rule: tests, then `limit_for` checks the `fsize` cap before falling back to `time` when `.rc` is missing, and counts V8's `heap out of memory` only with exit 134.** FR-8, FR-11
  - Done when: unit rows cover an unfinished exit 153 with a file at the cap → `file size` and `heap out of memory` with exit 1 → `None`; `needs_sandbox` tests show stdout, C++ stderr and JS stderr floods all report exactly `file size`; the full suite passes.

## T10 results (2026-11-05, macOS on Apple Silicon, Docker 29.9.2 linux/arm64)
NFR-1, median of 10 hello-world runs, seconds (host → sandbox):

| Step | Host | Sandbox | Overhead |
|---|---|---|---|
| JS run | 0.019 | 0.120 | +0.10 |
| C++ compile | 0.233 | 0.204 | −0.03 |
| C++ run | 0.003 | 0.087 | +0.08 |

All within the 1.5 s macOS budget. The UI examples: the four `EXAMPLES` give the same stdout
in the sandbox (Node 20.19) as with host Node 24.21, so their verdicts are unchanged.
The C++ side needs a model's conversion and is covered by the C++ tests. With
`DOCKER_HOST` pointing at a missing socket, `uv run js2cpp` prints
`Compile & run is disabled: Docker is not running. Start it and restart js2cpp.`, the
page config has Compile & run `visible: false`, and `run_js` returns a `setup` result.
Limits seen firing: endless output → `file size` (exit 153) after 0.06 s; endless loop
→ `time` (exit 124).
