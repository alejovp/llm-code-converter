# Spec 002 — Sandboxed execution
Status: draft

## Context and objective
Compile & run executes code the app did not write: the JavaScript a visitor pastes and the
C++ a model returns. Today both run as the app's own user, with the app's environment
(including the provider API keys), full network access and the whole filesystem in reach.
That is acceptable for a local tool on 127.0.0.1, but the goal is to host js2cpp publicly
on a Linux server, where any visitor could read the keys, read files on the server, or use
it to attack other machines.

Even compiling is unsafe: a C++ file that includes an arbitrary path makes the compiler
print that file's contents in its error messages.

Objective: an opt-in sandbox mode, meant for the public Linux deployment, in which every
step of Compile & run (JavaScript run, C++ compile, C++ run) is isolated from the network,
the app's files, its environment and other processes, under resource limits. Without
sandbox mode the tool works locally exactly as today, except that executed programs no
longer inherit the app's environment.

## Users
- A visitor of the public site who converts JavaScript and runs Compile & run.
- The operator who hosts the site and owns the API keys and the server.
- A developer running the tool locally, as today.

## User stories
- US-1. As the operator, I want visitor and model code to run isolated so that nobody can
  read my API keys or server files, or use my server to reach other machines.
- US-2. As the operator, I want each run bounded in time, memory and processes so that one
  program cannot make the site unusable for other visitors.
- US-3. As the operator, I want the app to refuse to run code unsandboxed when it is exposed
  publicly so that a configuration mistake cannot open the server.
- US-4. As a visitor, I want a clear message when my program hits a limit so that I know
  why it stopped.
- US-5. As a local developer, I want Compile & run to keep working without installing any
  sandbox tool.

## Definitions
- **Sandbox mode**: on when the operator enables it in the configuration; off by default.
- **Exposed**: the app listens on any address other than a loopback address
  (127.0.0.1, ::1, localhost).
- **Step**: one of JavaScript run, C++ compile, C++ run. Each step is one sandboxed process
  tree with its own working directory.
- **Allowed environment**: only `PATH`, `HOME` (set to the step's working directory) and
  `LANG`. No other variable reaches a step.

Limits per step (proposed defaults, operator-configurable is out of scope):

| Limit | JS run | C++ compile | C++ run |
|---|---|---|---|
| Wall-clock time | 10 s | 60 s | 10 s |
| CPU time | 10 s | 60 s | 10 s |
| Memory | 512 MiB | 1 GiB | 256 MiB |
| Processes + threads | 32 | 32 | 16 |
| Largest file written | 16 MiB | 64 MiB | 16 MiB |

## Functional requirements
- FR-1: THE SYSTEM SHALL start every step with only the allowed environment, in both modes.
- FR-2: WHILE sandbox mode is on, THE SYSTEM SHALL run every step inside the sandbox.
- FR-3: WHILE sandbox mode is on, THE SYSTEM SHALL give each step no network access: any
  attempt to open a connection, including to the server itself, fails.
- FR-4: WHILE sandbox mode is on, THE SYSTEM SHALL let a step write only inside its own
  working directory, and read only that directory plus the system files needed by the
  compiler and the JavaScript runtime; the app's files, the configuration file, home
  directories and other steps' directories are not visible.
- FR-5: WHILE sandbox mode is on, THE SYSTEM SHALL keep a step from seeing or signalling any
  process outside its own process tree, including the app.
- FR-6: WHILE sandbox mode is on, THE SYSTEM SHALL run each step as an unprivileged user that
  is not the app's user and has no administrative rights.
- FR-7: WHILE sandbox mode is on, THE SYSTEM SHALL enforce the limits table on each step.
- FR-8: IF a step is stopped by a limit, THEN THE SYSTEM SHALL show in the run's result which
  limit stopped it (time, memory, processes or file size) when it can be determined, and
  "stopped by a sandbox limit" otherwise.
- FR-9: IF sandbox mode is on and the sandbox cannot be started, THEN THE SYSTEM SHALL not
  run the step, never run it unsandboxed, and show a setup error naming what is missing.
- FR-10: IF the app is exposed, execution is enabled and sandbox mode is off, THEN THE
  SYSTEM SHALL refuse to start and print a message naming the two ways to fix it (enable
  sandbox mode or disable execution).
- FR-11: WHEN a program finishes within the limits, THE SYSTEM SHALL produce the same
  stdout, stderr, exit code and verdict as it would without the sandbox.

## Non-functional requirements
- NFR-1: Sandbox mode adds at most 0.5 s per step on the target server, measured as the
  median of 10 runs of a hello-world program with and without the sandbox.
- NFR-2: Sandbox mode works on Linux x86_64 and arm64 (the target is an Oracle Cloud
  Always Free ARM VM).
- NFR-3: `uv run pytest` still passes on macOS without the sandbox tool; sandbox tests
  skip when it is missing.
- NFR-4: No new Python runtime dependency.

## Edge cases
- A program that forks endlessly hits the process limit; the app and other steps keep
  working.
- A program that prints without end is cut at the existing 20k output clip and stopped by
  the time or file-size limit.
- Two visitors run at the same time: neither step can see the other's directory or process.
- The compiler is given `#include "/etc/passwd"` or a path to the app's files: compile fails
  with "file not found" or shows only harmless system content, never app files or secrets.
- A program reads `/proc` looking for the app's environment: it finds only its own
  processes.
- Locally on macOS, the toolchain still finds its SDK with the allowed environment only.

## Out of scope
- Usage limits for the public site: rate limits, queue size, input size, `max_tokens`,
  bring-your-own key (planned as Spec 003).
- Deployment: server setup, HTTPS, service manager, container image.
- Making the limit values configurable.
- Sandboxing on macOS or Windows.
- Login or access control.

## Completion criteria
- Every FR is verified by a test or, for behavior only observable on Linux with the sandbox
  tool installed, by a recorded manual check on the target VM.
- On the target VM, a set of hostile programs (read env via `/proc`, read the config file,
  open a socket, fork bomb, allocate 4 GiB, endless loop, include `/etc/passwd`, include the
  config file) each fail safely with the expected message.
- Locally on macOS, Compile & run behaves as before for the examples in the UI.

## Open questions
- [NEEDS CLARIFICATION] Constitution principle 5 says "the app binds to 127.0.0.1". Proposed
  amendment: "the app binds to 127.0.0.1 unless sandbox mode is on". It must be approved
  before the plan.
- [NEEDS CLARIFICATION] Are the limit values in the table acceptable?
- [NEEDS CLARIFICATION] FR-10: refuse to start (proposed), or start with execution disabled
  and a warning?
