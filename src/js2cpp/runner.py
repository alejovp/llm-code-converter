"""Compile the generated C++ and run both programs to check they agree.

This executes code produced by an LLM on your machine. It's meant for a local
dev tool: the app binds to 127.0.0.1 by default, and execution can be turned
off with JS2CPP_ALLOW_EXEC=0.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

MAX_OUTPUT = 20_000


@dataclass
class RunResult:
    ok: bool
    stdout: str = ""
    stderr: str = ""
    returncode: int | None = None
    seconds: float = 0.0
    stage: str = "run"  # "compile" | "run" | "setup"

    def summary(self) -> str:
        if self.stage == "setup":
            return self.stderr
        status = "OK" if self.ok else f"failed (exit {self.returncode})"
        return f"{self.stage} {status} in {self.seconds:.2f}s"


def execution_allowed() -> bool:
    return os.getenv("JS2CPP_ALLOW_EXEC", "1").lower() not in {"0", "false", "no"}


def find_cxx() -> str | None:
    for cand in (os.getenv("CXX"), "g++", "clang++"):
        if cand and shutil.which(cand):
            return cand
    return None


def find_js_runtime() -> list[str] | None:
    if shutil.which("node"):
        return ["node"]
    if shutil.which("bun"):
        return ["bun", "run"]
    return None


def _clip(s: str) -> str:
    return s if len(s) <= MAX_OUTPUT else s[:MAX_OUTPUT] + "\n... [output truncated]"


def _exec(cmd: list[str], *, stdin: str, timeout: float, cwd: str, stage: str) -> RunResult:
    start = time.perf_counter()
    try:
        proc = subprocess.run(
            cmd, input=stdin, capture_output=True, text=True, timeout=timeout, cwd=cwd
        )
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout.decode() if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        return RunResult(
            False,
            _clip(out),
            f"Timed out after {timeout:.0f}s",
            None,
            time.perf_counter() - start,
            stage,
        )
    return RunResult(
        proc.returncode == 0,
        _clip(proc.stdout),
        _clip(proc.stderr),
        proc.returncode,
        time.perf_counter() - start,
        stage,
    )


def run_js(code: str, stdin: str = "", timeout: float = 10) -> RunResult:
    runtime = find_js_runtime()
    if runtime is None:
        return RunResult(
            False, stderr="Install Node.js or Bun to run the JavaScript.", stage="setup"
        )
    with tempfile.TemporaryDirectory(prefix="js2cpp-") as tmp:
        path = Path(tmp, "main.js")
        path.write_text(code)
        return _exec([*runtime, str(path)], stdin=stdin, timeout=timeout, cwd=tmp, stage="run")


def run_cpp(
    code: str, stdin: str = "", std: str = "c++20", timeout: float = 10, compile_timeout: float = 60
) -> tuple[RunResult, RunResult | None]:
    """Compile then run. Returns (compile_result, run_result or None)."""
    cxx = find_cxx()
    if cxx is None:
        return RunResult(
            False, stderr="Install g++ or clang++ (or set CXX) to compile.", stage="setup"
        ), None
    with tempfile.TemporaryDirectory(prefix="js2cpp-") as tmp:
        src, exe = Path(tmp, "main.cpp"), Path(tmp, "main")
        src.write_text(code)
        comp = _exec(
            [cxx, f"-std={std}", "-O2", "-Wall", "-o", str(exe), str(src)],
            stdin="",
            timeout=compile_timeout,
            cwd=tmp,
            stage="compile",
        )
        if not comp.ok:
            return comp, None
        _exec([str(exe)], stdin=stdin, timeout=timeout, cwd=tmp, stage="run")
        return comp, _exec([str(exe)], stdin=stdin, timeout=timeout, cwd=tmp, stage="run")


def outputs_match(a: str, b: str) -> bool:
    """Compare stdout ignoring trailing whitespace on each line and at the end."""
    norm = lambda s: "\n".join(line.rstrip() for line in s.strip().splitlines())  # noqa: E731
    return norm(a) == norm(b)
