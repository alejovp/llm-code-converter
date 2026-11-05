# Plan 002 — Sandboxed execution
Spec: `specs/002-sandboxed-execution/spec.md` (approved 2026-11-05).

## Approach in one paragraph
Every step runs in a fresh, throwaway Docker container started from a small local image,
`js2cpp-sandbox:1`, that holds `g++` and `node`. The app writes the source into a new host
temp directory, mounts only that directory at `/work`, and runs one `docker run` per step
with no network, a read-only root filesystem, no capabilities, the host user's uid, and the
limits from the spec as Docker and kernel limits. Inside the container a fixed POSIX `sh`
wrapper clears the environment, enforces the wall-clock limit, sends the program's stdout and
stderr to files in `/work` (so a program that prints without end is stopped by the file-size
limit instead of filling the app's memory), and records the program's own run time. The host
toolchain (`g++`, `clang++`, `node`, `bun`) is no longer used.

## Files and responsibilities
| File | Change | FRs |
|---|---|---|
| `sandbox/Dockerfile` | New. `debian:trixie-slim` + `apt install g++ nodejs` (multi-arch: arm64 and amd64), no `ENV` besides Debian's `PATH`, `WORKDIR /work`. | FR-4, NFR-2 |
| `src/js2cpp/runner.py` | Sandbox constants and limits, pure command builders, sandbox check, `_exec` through Docker, `run_js`/`run_cpp` on top of it. Removes `find_cxx`, `find_js_runtime`, the `CXX` lookup and the untimed warm-up run. | FR-1…FR-11 |
| `src/js2cpp/app.py` | `build_verdict` shows setup failures as their own verdict; Compile & run visible only when execution is allowed **and** the sandbox is available; `main()` prints the sandbox problem at startup. | FR-9, FR-10 |
| `tests/test_runner.py` | Pure-function tests always run; container tests marked `needs_sandbox`. | all |
| `tests/test_app.py` | Visibility and setup-verdict tests with `runner.sandbox_problem` monkeypatched. | FR-9, FR-10 |
| `README.md`, `.env.example`, `AGENTS.md` | Requirements become Docker + one build command; security note; module map. | NFR-5 |

`converter.py`, `providers.py` and `examples.py` do not change.

## Constants (runner.py)
```python
SANDBOX_IMAGE = "js2cpp-sandbox:1"
BUILD_HINT = "docker build -t js2cpp-sandbox:1 sandbox/"


@dataclass(frozen=True)
class Limits:
    wall: int  # seconds
    cpu: int  # seconds
    memory_mib: int
    pids: int
    fsize_mib: int


JS_LIMITS = Limits(wall=10, cpu=10, memory_mib=512, pids=32, fsize_mib=16)
COMPILE_LIMITS = Limits(wall=60, cpu=60, memory_mib=1024, pids=32, fsize_mib=64)
RUN_LIMITS = Limits(wall=10, cpu=10, memory_mib=256, pids=16, fsize_mib=16)
```
The `timeout` and `compile_timeout` parameters of `run_js`/`run_cpp` stay, and override only
`wall` (and `cpu`, kept equal), so the existing tests and the app keep their signatures.

## Pure functions
- `docker_args(limits, workdir, name, uid, gid) -> list[str]`: the `docker run` options.
  ```
  docker run --rm -i --name <name>
    --network none                       # FR-3
    --read-only --tmpfs /tmp:size=16m    # FR-4
    -v <workdir>:/work -w /work          # FR-4: the only host path visible
    --user <uid>:<gid> --cap-drop ALL
    --security-opt no-new-privileges     # FR-6
    --memory <m>m --memory-swap <m>m     # FR-7 (swap disabled)
    --pids-limit <pids>                  # FR-7
    --ulimit cpu=<cpu>:<cpu+1>           # FR-7, SIGXCPU at soft limit
    --ulimit fsize=<bytes>:<bytes>       # FR-7
    --cpus 1                             # fair share between users (US-2)
    --pull never                         # FR-10: a removed image fails clearly, no pull
    js2cpp-sandbox:1
  ```
  Docker's PID namespace gives FR-5 with no extra flag.
- `inner_command(cmd, wall) -> list[str]`: what runs inside the container.
  ```
  env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/work LANG=C.UTF-8      # FR-2
    timeout -s TERM -k 1 <wall>                                         # wall limit
    sh -c 'unset PWD; s=$(date +%s%N); "$@" >.stdout 2>.stderr; rc=$?;
           e=$(date +%s%N); echo $rc >.rc;
           { <memory.events and pids.events, read with builtins> } >.events;
           echo $((e - s)) >.ns; exit $rc' sh <cmd...>
  ```
  `env -i` also drops the `HOSTNAME` variable Docker always sets; `unset PWD` drops the one
  `sh` exports. `timeout` signals the whole process group; `-k 1` adds a KILL for programs
  that ignore TERM. `.rc` and `.events` are written with shell builtins only (`echo`,
  `while read`), so they are recorded even when the process limit blocks every new process.
  `.events` holds the step's cgroup counters prefixed `memory.` and `pids.`.
- `parse_events(text) -> dict[str, int]`: `"memory.oom_kill 1"` lines to a dict.
- `limit_for(returncode, finished, events, stderr, seconds, limits, largest_file) -> str | None`
  (FR-8, FR-11). The exit code alone never names a limit: a program may exit with any code
  itself, and such a program finished within the limits (FR-11). First match wins:

  | Evidence | Limit shown |
  |---|---|
  | `.rc` missing, exit 153 and a file in the work dir reached the `fsize` cap (stderr flood: `sh` dies writing its own message into the capped `.stderr`) | `file size` |
  | `.rc` missing otherwise (the wrapper was killed by `timeout`) | `time` |
  | exit code 0 | `None` |
  | `memory.oom_kill` > 0, or exit 134 with V8's `heap out of memory` in stderr | `memory` |
  | `pids.max` > 0 | `processes` |
  | exit 153 (SIGXFSZ) and a file in the work dir reached the `fsize` cap | `file size` |
  | exit 152 (SIGXCPU) and `seconds` ≥ `cpu` − 1 | `time` |
  | exit > 128 (killed by a signal) and `memory.max` > 0 | `sandbox` (generic) |
  | anything else | `None` |
- `sandbox_problem_from(docker_path, returncode, stderr) -> str | None` (FR-9): maps the
  result of `docker image inspect js2cpp-sandbox:1` to `None` or one of:

  | Condition | Message |
  |---|---|
  | `docker` not on `PATH` | `Docker is not installed. Install Docker Desktop, OrbStack or Docker Engine, then run: <BUILD_HINT>` |
  | stderr has `permission denied` (Linux user outside the `docker` group) | `Docker is installed but your user cannot use it. On Linux, run: sudo usermod -aG docker $USER, log in again, then run: <BUILD_HINT>` |
  | stderr has `no such image` | `The sandbox image is missing. Run: <BUILD_HINT>` |
  | stderr has `cannot connect`, `failed to connect` or `daemon running` | `Docker is not running. Start it and restart js2cpp.` |
  | any other non-zero code | `The sandbox image is missing. Run: <BUILD_HINT>` |

## Effectful functions
- `sandbox_problem() -> str | None`: runs the check once (10 s timeout) and caches it with
  `functools.cache`; startup is FR-9's moment, so a later Docker start needs a restart, as
  the message says.
- `_exec(cmd, *, stdin, limits, workdir, stage) -> RunResult`:
  1. `name = "js2cpp-" + uuid4().hex`; argv = `["docker", *docker_args(...), *inner_command(cmd, limits.wall)]`.
  2. `subprocess.run(argv, input=stdin, capture_output=True, text=True, timeout=limits.wall + 30)`.
     Only Docker's own messages reach this stdout/stderr; the program's go to files.
  3. On the outer timeout: `docker kill <name>` (ignore errors), return a setup result
     `"The sandbox did not respond."` (FR-10).
  4. If `docker` is missing (`FileNotFoundError`), or neither `.stdout` nor `.rc` exists (the
     wrapper never ran: Docker exits 125 when it cannot start the container and 1 when the
     daemon is down): return a setup result with Docker's stderr (FR-10).
  5. Otherwise read `.stdout` and `.stderr` from `workdir`, only the first `MAX_OUTPUT + 1`
     characters, clip as today; `seconds` = `.ns` / 1e9 if positive, else the measured wall
     time; `limit = limit_for(...)` with `finished` = `.rc` exists, the parsed `.events`, and
     the largest file size in `workdir`.
- `run_js(code, stdin, timeout)`: new temp dir → `main.js` → `_exec(["node", "main.js"], …, JS_LIMITS)`.
- `run_cpp(code, stdin, std, timeout, compile_timeout)`:
  1. temp dir A → `main.cpp` → `_exec(["g++", f"-std={std}", "-O2", "-Wall", "-o", "main", "main.cpp"], …, COMPILE_LIMITS)`.
  2. If it compiled: temp dir B, copy only `main` into it, `_exec(["./main"], …, RUN_LIMITS)`.
     A separate directory keeps FR-4's "other steps' directories are not visible": the run
     never sees the source or the compiler's files.
- `RunResult` gains `limit: str | None = None`; `summary()` returns
  `"<stage> stopped by the sandbox: <limit> limit after <s>s"` for a named limit and
  `"<stage> stopped by a sandbox limit after <s>s"` for `sandbox`. Output panels and the JS verdict detail already use `summary()`, so FR-8 reaches
  the UI with no other change.

## app.py
- `build_verdict`: first rule: if `comp.stage == "setup"` or `js_res` / `cpp_res` has
  `stage == "setup"` → `Verdict("warn", "Sandbox unavailable", <its stderr>)` (FR-10). All
  other rules unchanged.
- `build_ui`: `visible=runner.execution_allowed() and runner.sandbox_problem() is None` (FR-9).
- `main()`: if execution is allowed and `sandbox_problem()` returns a message, print
  `Compile & run is disabled: <message>` before launching (FR-9). Converting is untouched.

## Decisions (with the rejected alternative)
| Decision | Rejected | Why |
|---|---|---|
| Docker container per step | nsjail (Linux only) + macOS `sandbox-exec` | One sandbox for macOS and Linux; `sandbox-exec` is deprecated and has no memory or process limits. Approved 2026-11-05. |
| Image built locally from `sandbox/Dockerfile` | Pulling a published image | Nothing to publish or trust; the image matches the host CPU (arm64 on Apple Silicon and Oracle). |
| `debian:trixie-slim` with apt `g++` and `nodejs` | `node:*-slim` + g++ | The node images add `NODE_VERSION`/`YARN_VERSION` env vars and a `node` user; trixie gives g++ 14 (C++23) and Node 20 in one apt line. |
| Host uid/gid for the container user | `nobody` (65534) | The mounted temp dir is `0700` and owned by the host user; with `nobody` the step could not write and the app could not delete it. The uid has no capabilities and no host path except its own `/work`, which satisfies FR-6. |
| Program output to files + file-size limit | Capturing the program's stdout through Docker | An endless printer would fill the app's memory before the 20k clip; the file is capped at the step's `fsize`. |
| Run time measured inside the container | Wall time around `docker run` | Container start (~0.3–1 s) would swamp the JS vs C++ times in the verdict. |
| Drop the untimed warm-up run | Keep it | It worked around macOS's first-launch check; the binary now runs on Linux inside the container, and the warm-up would cost one more container start. |
| FR-8 from `.rc` plus the cgroup counters (`memory.events`, `pids.events`) | Exit codes alone (first version) | Validation found programs exiting with 124/137/152/153 on their own were reported as limits (breaks FR-11), and process or V8-heap stops named no limit. The kernel's counters say which limit fired. |
| Read the counters inside the container | `docker inspect` of the stopped container | `--rm` removes it, and `inspect` only reports `OOMKilled`, not the process limit. |
| Check the sandbox once at startup | Check on every click | FR-9 asks for startup; FR-10 already covers Docker failing later. |

## Test strategy (`uv run pytest`)
Always run (no Docker needed, NFR-3):
- `docker_args`: contains each flag above with the values from each `Limits`; the only `-v`
  is `<workdir>:/work`; no `--privileged`, no `--network host`, no `-e`.
- `inner_command`: starts with `env -i` and exactly the three allowed variables; contains
  `timeout -s TERM -k 1 <wall>`.
- `parse_events` and `limit_for`: every table row, plus a finished program exiting 124,
  137, 152 or 153 with no counters → `None`.
- `sandbox_problem_from`: the four messages and `None`.
- `_exec` with `subprocess.run` monkeypatched: code 125 → setup result; `FileNotFoundError`
  → setup result; `TimeoutExpired` → `docker kill <name>` called and setup result; normal
  exit → stdout/stderr read from the files and clipped, `seconds` from `.ns`.
- `RunResult.summary()` with and without `limit`.
- `app`: `build_verdict` setup rule; `build_ui` hides Compile & run when `sandbox_problem`
  returns a message and shows it when it returns `None`; existing tests patch
  `sandbox_problem` so they never call Docker.

Marked `needs_sandbox` (skip unless `sandbox_problem() is None`):
- The existing behavior tests, moved over: JS run, compile + run, compile error, timeout,
  stdin, same stdout as before (FR-11).
- Hostile programs, one test each, as listed in the spec's completion criteria: env via
  `/proc/1/environ` and `/proc/*/environ` has no API key and the app's PID is not visible
  (FR-2, FR-5); reading `.env` and `/Users` or `/home` fails (FR-4); a socket to `1.1.1.1:53`
  and to the host fails (FR-3); fork bomb → process error, test process still fine (FR-7);
  4 GiB allocation → `memory` limit (FR-8); endless loop → `time` limit; endless printing
  → `file size` or `time` limit, output clipped (FR-8); `#include "/etc/passwd"` shows only
  the container's file; `#include` of the app's `.env` path → "No such file" (FR-4); `id -u`
  not 0 and no capabilities in `/proc/self/status` (FR-6).
- The UI examples give the same verdict as before (completion criteria).

Manual, recorded in `tasks.md`: NFR-1 timing (median of 10 hello-world runs per step) on
macOS and on the Oracle VM; NFR-5 setup on a clean machine.

## Constitution
- Principle 1: Docker approved 2026-11-05 (spec, Decisions).
- Principle 4: the container tests skip without Docker, like today's g++/node tests.
- Principle 5 needs no change: the app still binds to 127.0.0.1.
