"""Compile the generated C++ and run both programs to check they agree.

Code written by an LLM or pasted by a user runs only inside a throwaway Docker
container per step (image js2cpp-sandbox:1), with no network, no host files,
no environment from the app, and time, memory, process and file-size limits.
Execution can be turned off with JS2CPP_ALLOW_EXEC=0.
"""

from __future__ import annotations

import functools
import math
import os
import shutil
import subprocess
import tempfile
import time
import uuid
from dataclasses import dataclass, replace
from pathlib import Path

MAX_OUTPUT = 20_000
SANDBOX_IMAGE = "js2cpp-sandbox:1"
BUILD_HINT = "docker build -t js2cpp-sandbox:1 sandbox/"
ALLOWED_ENV = ["PATH=/usr/local/bin:/usr/bin:/bin", "HOME=/work", "LANG=C.UTF-8"]
WRAPPER = (
    'unset PWD; s=$(date +%s%N); "$@" >.stdout 2>.stderr; rc=$?; '
    "echo $(( $(date +%s%N) - s )) >.ns; exit $rc"
)
NOT_RESPONDING = "The sandbox did not respond."
LIMIT_CODES = {124: "time", 137: "memory", 152: "time", 153: "file size"}


@dataclass(frozen=True)
class Limits:
    wall: int
    cpu: int
    memory_mib: int
    pids: int
    fsize_mib: int


JS_LIMITS = Limits(wall=10, cpu=10, memory_mib=512, pids=32, fsize_mib=16)
COMPILE_LIMITS = Limits(wall=60, cpu=60, memory_mib=1024, pids=32, fsize_mib=64)
RUN_LIMITS = Limits(wall=10, cpu=10, memory_mib=256, pids=16, fsize_mib=16)


@dataclass
class RunResult:
    ok: bool
    stdout: str = ""
    stderr: str = ""
    returncode: int | None = None
    seconds: float = 0.0
    stage: str = "run"  # "compile" | "run" | "setup"
    limit: str | None = None

    def summary(self) -> str:
        if self.stage == "setup":
            return self.stderr
        if self.limit:
            return (
                f"{self.stage} stopped by the sandbox: {self.limit} limit after {self.seconds:.2f}s"
            )
        status = "OK" if self.ok else f"failed (exit {self.returncode})"
        return f"{self.stage} {status} in {self.seconds:.2f}s"


def execution_allowed() -> bool:
    return os.getenv("JS2CPP_ALLOW_EXEC", "1").lower() not in {"0", "false", "no"}


def docker_args(limits: Limits, workdir: str | Path, name: str, uid: int, gid: int) -> list[str]:
    memory = f"{limits.memory_mib}m"
    fsize = limits.fsize_mib * 1024 * 1024
    return [
        "run",
        "--rm",
        "-i",
        "--name",
        name,
        "--network",
        "none",
        "--read-only",
        "--tmpfs",
        "/tmp:size=16m",
        "-v",
        f"{workdir}:/work",
        "-w",
        "/work",
        "--user",
        f"{uid}:{gid}",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--memory",
        memory,
        "--memory-swap",
        memory,
        "--pids-limit",
        str(limits.pids),
        "--ulimit",
        f"cpu={limits.cpu}:{limits.cpu + 1}",
        "--ulimit",
        f"fsize={fsize}:{fsize}",
        "--cpus",
        "1",
        SANDBOX_IMAGE,
    ]


def inner_command(cmd: list[str], wall: int) -> list[str]:
    return [
        "env",
        "-i",
        *ALLOWED_ENV,
        "timeout",
        "-s",
        "TERM",
        "-k",
        "1",
        str(wall),
        "sh",
        "-c",
        WRAPPER,
        "sh",
        *cmd,
    ]


def limit_from_returncode(returncode: int | None) -> str | None:
    return LIMIT_CODES.get(returncode) if returncode is not None else None


def sandbox_problem_from(docker_path: str | None, returncode: int, stderr: str) -> str | None:
    if docker_path is None:
        return (
            "Docker is not installed. Install Docker Desktop, OrbStack or Docker Engine, "
            f"then run: {BUILD_HINT}"
        )
    if returncode == 0:
        return None
    low = stderr.lower()
    if "no such image" not in low and any(
        key in low for key in ("cannot connect", "failed to connect", "daemon running")
    ):
        return "Docker is not running. Start it and restart js2cpp."
    return f"The sandbox image is missing. Run: {BUILD_HINT}"


@functools.cache
def sandbox_problem() -> str | None:
    docker = shutil.which("docker")
    if docker is None:
        return sandbox_problem_from(None, 1, "")
    try:
        proc = subprocess.run(
            [docker, "image", "inspect", SANDBOX_IMAGE], capture_output=True, text=True, timeout=10
        )
    except subprocess.TimeoutExpired:
        return sandbox_problem_from(docker, 1, "cannot connect")
    return sandbox_problem_from(docker, proc.returncode, proc.stderr)


def _clip(s: str) -> str:
    return s if len(s) <= MAX_OUTPUT else s[:MAX_OUTPUT] + "\n... [output truncated]"


def _read(path: Path) -> str:
    with path.open(encoding="utf-8", errors="replace") as f:
        return _clip(f.read(MAX_OUTPUT + 1))


def _inner_seconds(workdir: Path) -> float | None:
    try:
        return int(Path(workdir, ".ns").read_text().strip()) / 1e9
    except (OSError, ValueError):
        return None


def _exec(
    cmd: list[str], *, stdin: str, limits: Limits, workdir: str | Path, stage: str
) -> RunResult:
    workdir = Path(workdir)
    name = f"js2cpp-{uuid.uuid4().hex}"
    argv = [
        "docker",
        *docker_args(limits, workdir, name, os.getuid(), os.getgid()),
        *inner_command(cmd, limits.wall),
    ]
    start = time.perf_counter()
    try:
        proc = subprocess.run(
            argv, input=stdin, capture_output=True, text=True, timeout=limits.wall + 30
        )
    except FileNotFoundError:
        return RunResult(False, stderr=sandbox_problem_from(None, 1, "") or "", stage="setup")
    except subprocess.TimeoutExpired:
        try:
            subprocess.run(["docker", "kill", name], capture_output=True, timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            pass
        return RunResult(False, stderr=NOT_RESPONDING, stage="setup")
    wall = time.perf_counter() - start
    out_path = workdir / ".stdout"
    if not out_path.exists():
        message = proc.stderr.strip() or "Docker could not start the sandbox."
        return RunResult(False, stderr=message, returncode=proc.returncode, stage="setup")
    err_path = workdir / ".stderr"
    return RunResult(
        proc.returncode == 0,
        _read(out_path),
        _read(err_path) if err_path.exists() else "",
        proc.returncode,
        _inner_seconds(workdir) or wall,
        stage,
        limit_from_returncode(proc.returncode),
    )


def _with_time(limits: Limits, seconds: float) -> Limits:
    whole = max(1, math.ceil(seconds))
    return replace(limits, wall=whole, cpu=whole)


def run_js(code: str, stdin: str = "", timeout: float = JS_LIMITS.wall) -> RunResult:
    with tempfile.TemporaryDirectory(prefix="js2cpp-") as tmp:
        Path(tmp, "main.js").write_text(code)
        return _exec(
            ["node", "main.js"],
            stdin=stdin,
            limits=_with_time(JS_LIMITS, timeout),
            workdir=tmp,
            stage="run",
        )


def run_cpp(
    code: str,
    stdin: str = "",
    std: str = "c++20",
    timeout: float = RUN_LIMITS.wall,
    compile_timeout: float = COMPILE_LIMITS.wall,
) -> tuple[RunResult, RunResult | None]:
    """Compile then run. Returns (compile_result, run_result or None)."""
    with (
        tempfile.TemporaryDirectory(prefix="js2cpp-") as build,
        tempfile.TemporaryDirectory(prefix="js2cpp-") as run_dir,
    ):
        Path(build, "main.cpp").write_text(code)
        comp = _exec(
            ["g++", f"-std={std}", "-O2", "-Wall", "-o", "main", "main.cpp"],
            stdin="",
            limits=_with_time(COMPILE_LIMITS, compile_timeout),
            workdir=build,
            stage="compile",
        )
        if not comp.ok:
            return comp, None
        shutil.copy2(Path(build, "main"), Path(run_dir, "main"))
        return comp, _exec(
            ["./main"],
            stdin=stdin,
            limits=_with_time(RUN_LIMITS, timeout),
            workdir=run_dir,
            stage="run",
        )


def outputs_match(a: str, b: str) -> bool:
    """Compare stdout ignoring trailing whitespace on each line and at the end."""
    norm = lambda s: "\n".join(line.rstrip() for line in s.strip().splitlines())  # noqa: E731
    return norm(a) == norm(b)
