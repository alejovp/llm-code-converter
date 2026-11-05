# Spec 002 — Sandboxed execution
Status: implemented

## Context and objective
Compile & run executes code the app did not write: the JavaScript a user pastes and the
C++ a model returns. A model is an untrusted author: it can write harmful code by mistake,
or be steered into it by instructions hidden in the pasted JavaScript. Today both programs
run as the app's own user, with the app's environment (including the provider API keys),
full network access and the whole filesystem in reach. That is unsafe on a developer's
machine and unacceptable on the planned public Linux server, where any visitor could read
the keys, read files, or use the server to attack other machines.

Even compiling is unsafe: a C++ file that includes an arbitrary path makes the compiler
print that file's contents in its error messages.

Objective: every step of Compile & run (JavaScript run, C++ compile, C++ run) always runs
inside a sandbox, locally and in production, isolated from the network, the app's files,
its environment and other processes, under resource limits. There is no setting to run code
unsandboxed: if the sandbox is unavailable, Compile & run is unavailable and converting
still works.

## Users
- A developer running the tool locally on macOS or Linux.
- A visitor of the planned public site who converts JavaScript and runs Compile & run.
- The operator who hosts the site and owns the API keys and the server.

## User stories
- US-1. As a developer or operator, I want generated and pasted code to run isolated so that
  it cannot read my API keys or files, or reach the network.
- US-2. As the operator, I want each run bounded in time, memory and processes so that one
  program cannot make the app unusable for others.
- US-3. As a developer or operator, I want no way to run code unsandboxed so that a
  configuration mistake cannot expose my machine or server.
- US-4. As a user, I want a clear message when my program hits a limit so that I know why it
  stopped.
- US-5. As a developer without the sandbox installed, I want converting to keep working and
  to be told how to enable Compile & run.

## Definitions
- **Step**: one of JavaScript run, C++ compile, C++ run. Each step is one sandboxed process
  tree with its own working directory.
- **Allowed environment**: only `PATH`, `HOME` (set to the step's working directory) and
  `LANG`. No other variable reaches a step.

Limits per step (proposed defaults; making them configurable is out of scope):

| Limit | JS run | C++ compile | C++ run |
|---|---|---|---|
| Wall-clock time | 10 s | 60 s | 10 s |
| CPU time | 10 s | 60 s | 10 s |
| Memory | 512 MiB | 1 GiB | 256 MiB |
| Processes + threads | 32 | 32 | 16 |
| Largest file written | 16 MiB | 64 MiB | 16 MiB |

## Functional requirements
- FR-1: THE SYSTEM SHALL run every step inside the sandbox, with no setting or fallback that
  runs a step outside it.
- FR-2: THE SYSTEM SHALL start every step with only the allowed environment.
- FR-3: THE SYSTEM SHALL give each step no network access: any attempt to open a connection,
  including to the host machine, fails.
- FR-4: THE SYSTEM SHALL let a step write only inside its own working directory, and read
  only that directory plus the files of the compiler and the JavaScript runtime; the app's
  files, the configuration file, home directories and other steps' directories are not
  visible.
- FR-5: THE SYSTEM SHALL keep a step from seeing or signalling any process outside its own
  process tree, including the app.
- FR-6: THE SYSTEM SHALL run each step as an unprivileged user with no administrative rights
  over the host.
- FR-7: THE SYSTEM SHALL enforce the limits table on each step.
- FR-8: IF a step is stopped by a limit, THEN THE SYSTEM SHALL show in the run's result which
  limit stopped it (time, memory, processes or file size) when it can be determined, and
  "stopped by a sandbox limit" otherwise.
- FR-9: WHEN the app starts and the sandbox is unavailable, THE SYSTEM SHALL hide Compile &
  run, keep converting available, and print at startup what is missing and how to install it.
- FR-10: IF the sandbox fails while running a step, THEN THE SYSTEM SHALL not run the step
  and show a setup error naming what failed.
- FR-11: WHEN a program finishes within the limits, THE SYSTEM SHALL produce the same
  stdout, exit code and verdict as it would without the sandbox.

## Non-functional requirements
- NFR-1: The sandbox adds at most 0.5 s per step on the Linux server and at most 1.5 s per
  step on macOS, measured as the median of 10 runs of a hello-world program.
- NFR-2: The sandbox works on Linux x86_64 and arm64 (the target server is an Oracle Cloud
  Always Free ARM VM) and on macOS with Apple Silicon.
- NFR-3: `uv run pytest` passes without the sandbox installed; sandbox tests skip when it is
  missing.
- NFR-4: No new Python runtime dependency.
- NFR-5: Enabling the sandbox on a new machine takes at most one install command plus one
  setup command, documented in the README.

## Edge cases
- A program that forks endlessly hits the process limit; the app and other steps keep
  working.
- A program that prints without end is cut at the existing 20k output clip and stopped by
  the time or file-size limit.
- Two users run at the same time: neither step can see the other's directory or process.
- The compiler is given `#include "/etc/passwd"` or a path to the app's files: compile fails
  with "file not found" or shows only harmless toolchain content, never app files or secrets.
- A program reads `/proc` looking for the app's environment: it finds only its own
  processes.
- Execution disabled by configuration (`JS2CPP_ALLOW_EXEC=0`) behaves as today, whether or
  not the sandbox is available.

## Out of scope
- Usage limits for the public site: rate limits, queue size, input size, `max_tokens`,
  bring-your-own key (planned as Spec 003).
- Deployment: server setup, HTTPS, service manager.
- Making the limit values configurable.
- Native Windows. WSL2 counts as Linux; the README points Windows users to it.
- Login or access control.

## Completion criteria
- Every FR is verified by a test or, where it needs the sandbox installed, by a recorded
  manual check on macOS and on the target VM.
- On both platforms, a set of hostile programs (read env via `/proc`, read the config file,
  open a socket, fork bomb, allocate 4 GiB, endless loop, include `/etc/passwd`, include the
  config file) each fail safely with the expected message.
- The UI examples give the same verdict as before.

## Decisions
- 2026-11-05: Docker approved as the sandbox tool (constitution principle 1: new runtime
  dependency). The limits table is approved as written.
- The app still binds to 127.0.0.1 (principle 5 unchanged); a public binding belongs to the
  deployment work, which is out of scope here.
