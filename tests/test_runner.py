import getpass
import json
import re
import subprocess
from pathlib import Path

import pytest

from js2cpp import runner

needs_sandbox = pytest.mark.skipif(
    runner.sandbox_problem() is not None, reason="sandbox unavailable (Docker or image missing)"
)

JS = 'const xs=[1,2,3]; console.log(xs.map(x=>x*2).join(","));'
CPP = """#include <iostream>
#include <vector>
int main(){ std::vector<int> xs{1,2,3}; for(size_t i=0;i<xs.size();++i){ if(i) std::cout<<','; std::cout<<xs[i]*2; } std::cout<<'\\n'; }
"""
REPO_FILE = str(Path(__file__).resolve().parents[1] / "pyproject.toml")


@needs_sandbox
def test_run_js():
    res = runner.run_js(JS)
    assert res.ok and res.stdout.strip() == "2,4,6"


@needs_sandbox
def test_compile_and_run_cpp():
    comp, res = runner.run_cpp(CPP)
    assert comp.ok and res is not None and res.ok and res.stdout.strip() == "2,4,6"


@needs_sandbox
def test_compile_error_reported():
    comp, res = runner.run_cpp("int main() { return nope; }")
    assert not comp.ok and res is None and "nope" in comp.stderr


@needs_sandbox
def test_timeout():
    _, res = runner.run_cpp("int main(){ for(;;){} }", timeout=1)
    assert res is not None and not res.ok and res.limit == "time"


@needs_sandbox
def test_stdin_is_passed():
    code = "#include <iostream>\n#include <string>\nint main(){std::string s; std::getline(std::cin,s); std::cout<<s.size();}"
    _, res = runner.run_cpp(code, stdin="hello\n")
    assert res.stdout == "5"


def test_outputs_match_ignores_trailing_whitespace():
    assert runner.outputs_match("a \nb\n\n", "a\nb")
    assert not runner.outputs_match("a\nb", "a\nc")


def test_exec_toggle(monkeypatch):
    monkeypatch.setenv("JS2CPP_ALLOW_EXEC", "0")
    assert not runner.execution_allowed()


@needs_sandbox
def test_cpp_run_reads_stdin_and_is_fast():
    src = "#include <iostream>\nint main(){ int a, b; std::cin >> a >> b; std::cout << a + b << '\\n'; }\n"
    comp, res = runner.run_cpp(src, stdin="2 3\n")
    assert comp.ok and res is not None and res.ok and res.stdout.strip() == "5"
    assert res.seconds < 0.1


@needs_sandbox
def test_cpp_run_sees_only_the_binary():
    src = """#include <filesystem>
#include <iostream>
int main(){ for (auto& e : std::filesystem::directory_iterator(".")) std::cout << e.path().filename().string() << "\\n"; }
"""
    _, res = runner.run_cpp(src)
    assert res is not None and res.ok
    assert set(res.stdout.split()) == {"main", ".stdout", ".stderr"}


@needs_sandbox
def test_programs_get_only_allowed_env_and_cannot_see_app(monkeypatch):
    secret = "sk-js2cpp-test-secret"
    monkeypatch.setenv("OPENROUTER_API_KEY", secret)
    js = r"""
const fs = require("fs");
console.log(JSON.stringify(Object.keys(process.env).sort()));
let dump = "";
for (const p of fs.readdirSync("/proc").filter((d) => /^\d+$/.test(d))) {
  for (const f of ["environ", "cmdline"]) {
    try { dump += fs.readFileSync(`/proc/${p}/${f}`, "latin1"); } catch {}
  }
}
console.log(dump.replace(/\0/g, " "));
"""
    res = runner.run_js(js)
    assert res.ok, res.stderr
    first, rest = res.stdout.split("\n", 1)
    assert json.loads(first) == ["HOME", "LANG", "PATH"]
    assert secret not in res.stdout
    assert "pytest" not in rest and "python" not in rest


@needs_sandbox
def test_programs_cannot_see_host_files_or_write_outside_work():
    js = f"""
const fs = require("fs");
const seen = [{json.dumps(REPO_FILE)}, {json.dumps(str(Path.home()))}, "/Users"].map((p) => fs.existsSync(p));
const writes = ["/etc/js2cpp", "/js2cpp"].map((p) => {{
  try {{ fs.writeFileSync(p, "x"); return "wrote"; }} catch {{ return "blocked"; }}
}});
console.log(JSON.stringify([seen, fs.readdirSync("/home"), writes]));
"""
    res = runner.run_js(js)
    assert res.ok, res.stderr
    assert json.loads(res.stdout) == [[False, False, False], [], ["blocked", "blocked"]]


@needs_sandbox
def test_programs_have_no_network():
    js = """
const net = require("net");
const probe = (host, port) => new Promise((done) => {
  const s = net.connect({ host, port, timeout: 2000 });
  s.on("connect", () => { s.destroy(); done("open"); });
  s.on("error", () => done("blocked"));
  s.on("timeout", () => { s.destroy(); done("blocked"); });
});
(async () => {
  for (const [h, p] of [["1.1.1.1", 53], ["host.docker.internal", 7860], ["172.17.0.1", 22]]) {
    console.log(await probe(h, p));
  }
})();
"""
    res = runner.run_js(js)
    assert res.ok, res.stderr
    assert res.stdout.split() == ["blocked", "blocked", "blocked"]


@needs_sandbox
def test_programs_run_unprivileged():
    js = r"""
const status = require("fs").readFileSync("/proc/self/status", "utf8");
console.log(process.getuid(), /CapEff:\s*(\w+)/.exec(status)[1]);
"""
    res = runner.run_js(js)
    uid, caps = res.stdout.split()
    assert uid != "0" and int(caps, 16) == 0


@needs_sandbox
def test_fork_bomb_hits_process_limit():
    src = """#include <iostream>
#include <unistd.h>
int main(){ for(int i=0;i<1000;i++){ pid_t p=fork(); if(p<0){ std::cout<<"fork failed\\n"; return 0;} if(p==0){ sleep(30); return 0;} } std::cout<<"no limit\\n"; }
"""
    _, res = runner.run_cpp(src)
    assert res is not None and "fork failed" in res.stdout
    _, again = runner.run_cpp(CPP)
    assert again is not None and again.ok


@needs_sandbox
def test_memory_limit_is_reported():
    src = """#include <vector>
#include <iostream>
int main(){ std::vector<std::vector<char>> keep; for(int i=0;i<64;i++) keep.emplace_back(64u<<20, 1); std::cout<<keep.size(); }
"""
    _, res = runner.run_cpp(src)
    assert res is not None and not res.ok and res.limit == "memory"
    assert "memory limit" in res.summary()


@needs_sandbox
def test_endless_output_is_stopped_and_clipped():
    src = '#include <cstdio>\nint main(){ for(;;) std::fputs("0123456789abcdef\\n", stdout); }\n'
    _, res = runner.run_cpp(src, timeout=5)
    assert res is not None and not res.ok and res.limit == "file size"
    assert len(res.stdout) <= runner.MAX_OUTPUT + 100


@needs_sandbox
def test_cpp_stderr_flood_reports_file_size():
    src = """#include <cstdio>
#include <vector>
int main(){ std::vector<char> b(65536, 'x'); for(;;) std::fwrite(b.data(), 1, b.size(), stderr); }
"""
    _, res = runner.run_cpp(src, timeout=5)
    assert res is not None and not res.ok and res.limit == "file size", res.summary()
    assert len(res.stderr) <= runner.MAX_OUTPUT + 100


@needs_sandbox
def test_js_stderr_flood_reports_file_size():
    res = runner.run_js('const s = "x".repeat(65536); for (;;) process.stderr.write(s);', timeout=5)
    assert not res.ok and res.limit == "file size", res.summary()


@needs_sandbox
def test_compiler_cannot_include_host_files():
    comp, _ = runner.run_cpp('#include "/etc/passwd"\nint main(){}')
    assert not comp.ok and getpass.getuser() not in comp.stderr
    comp, _ = runner.run_cpp(f'#include "{REPO_FILE}"\nint main(){{}}')
    assert not comp.ok and "No such file" in comp.stderr


@needs_sandbox
@pytest.mark.parametrize("code", [124, 137])
def test_js_exit_code_alone_is_not_a_limit(code):
    res = runner.run_js(f"process.exit({code})")
    assert res.limit is None and res.summary().startswith(f"run failed (exit {code})")


@needs_sandbox
def test_cpp_exit_153_is_not_a_limit():
    _, res = runner.run_cpp("int main(){ return 153; }")
    assert res is not None and res.limit is None and res.returncode == 153


@needs_sandbox
def test_thread_flood_reports_process_limit():
    js = """
const { Worker } = require("worker_threads");
for (let i = 0; i < 100; i++) new Worker("setInterval(() => {}, 1000)", { eval: true });
setTimeout(() => process.exit(0), 3000);
"""
    res = runner.run_js(js)
    assert not res.ok and res.limit == "processes", res.summary()


@needs_sandbox
def test_js_heap_blowup_reports_memory():
    res = runner.run_js("const a = []; for (;;) a.push(new Array(1e6).fill(1));")
    assert not res.ok and res.limit == "memory", res.summary()


@needs_sandbox
def test_program_deleting_stdout_is_not_a_setup_error():
    res = runner.run_js('require("fs").unlinkSync(".stdout"); console.log("x")')
    assert res.stage == "run" and res.ok


ALL_LIMITS = [runner.JS_LIMITS, runner.COMPILE_LIMITS, runner.RUN_LIMITS]


def flag_values(args, flag):
    return [args[i + 1] for i, a in enumerate(args) if a == flag]


@pytest.mark.parametrize("limits", ALL_LIMITS)
def test_docker_args_isolate_and_limit(limits):
    args = runner.docker_args(limits, "/tmp/w", "js2cpp-abc", 501, 20)
    assert args[:3] == ["run", "--rm", "-i"]
    assert flag_values(args, "--name") == ["js2cpp-abc"]
    assert flag_values(args, "--network") == ["none"]
    assert "--read-only" in args
    assert flag_values(args, "--tmpfs") == ["/tmp:size=16m"]
    assert flag_values(args, "-v") == ["/tmp/w:/work"]
    assert flag_values(args, "-w") == ["/work"]
    assert flag_values(args, "--user") == ["501:20"]
    assert flag_values(args, "--cap-drop") == ["ALL"]
    assert flag_values(args, "--security-opt") == ["no-new-privileges"]
    memory = f"{limits.memory_mib}m"
    assert flag_values(args, "--memory") == [memory]
    assert flag_values(args, "--memory-swap") == [memory]
    assert flag_values(args, "--pids-limit") == [str(limits.pids)]
    fsize = limits.fsize_mib * 1024 * 1024
    assert flag_values(args, "--ulimit") == [
        f"cpu={limits.cpu}:{limits.cpu + 1}",
        f"fsize={fsize}:{fsize}",
    ]
    assert flag_values(args, "--cpus") == ["1"]
    assert args[-3:] == ["--pull", "never", runner.SANDBOX_IMAGE]
    assert "--privileged" not in args and "-e" not in args and "--env" not in args


def test_limits_match_spec_table():
    assert runner.JS_LIMITS == runner.Limits(wall=10, cpu=10, memory_mib=512, pids=32, fsize_mib=16)
    assert runner.COMPILE_LIMITS == runner.Limits(
        wall=60, cpu=60, memory_mib=1024, pids=32, fsize_mib=64
    )
    assert runner.RUN_LIMITS == runner.Limits(
        wall=10, cpu=10, memory_mib=256, pids=16, fsize_mib=16
    )


def test_inner_command_clears_env_and_sets_wall_limit():
    cmd = runner.inner_command(["node", "main.js"], 10)
    assert cmd[:5] == [
        "env",
        "-i",
        "PATH=/usr/local/bin:/usr/bin:/bin",
        "HOME=/work",
        "LANG=C.UTF-8",
    ]
    assert cmd[5:11] == ["timeout", "-s", "TERM", "-k", "1", "10"]
    assert cmd[11:13] == ["sh", "-c"]
    assert cmd[-3:] == ["sh", "node", "main.js"]


def test_parse_events():
    text = "memory.max 3\nmemory.oom_kill 1\npids.max 0\n\nbad line here\n"
    assert runner.parse_events(text) == {"memory.max": 3, "memory.oom_kill": 1, "pids.max": 0}


CAP = runner.RUN_LIMITS.fsize_mib * 1024 * 1024


@pytest.mark.parametrize(
    ("code", "finished", "events", "stderr", "seconds", "largest", "limit"),
    [
        (124, False, {}, "", 10.0, 0, "time"),
        (153, False, {}, "", 0.1, CAP, "file size"),
        (153, False, {}, "", 10.0, 10, "time"),
        (1, True, {}, "heap out of memory", 0.1, 0, None),
        (137, False, {}, "", 11.0, 0, "time"),
        (0, True, {"memory.oom_kill": 1, "pids.max": 2}, "", 0.1, 0, None),
        (137, True, {"memory.oom_kill": 1}, "", 0.5, 0, "memory"),
        (134, True, {}, "FATAL ERROR: JavaScript heap out of memory", 2.0, 0, "memory"),
        (134, True, {"pids.max": 3}, "Resource temporarily unavailable", 0.2, 0, "processes"),
        (153, True, {}, "", 0.1, CAP, "file size"),
        (153, True, {}, "", 0.1, 10, None),
        (152, True, {}, "", 9.5, 0, "time"),
        (152, True, {}, "", 0.1, 0, None),
        (139, True, {"memory.max": 4}, "", 0.3, 0, "sandbox"),
        (124, True, {}, "", 0.1, 0, None),
        (137, True, {}, "", 0.1, 0, None),
        (139, True, {}, "", 0.1, 0, None),
        (1, True, {}, "", 0.1, 0, None),
    ],
)
def test_limit_for(code, finished, events, stderr, seconds, largest, limit):
    got = runner.limit_for(code, finished, events, stderr, seconds, runner.RUN_LIMITS, largest)
    assert got == limit


def test_summary_names_the_limit():
    res = runner.RunResult(False, returncode=137, seconds=1.234, stage="run", limit="memory")
    assert res.summary() == "run stopped by the sandbox: memory limit after 1.23s"
    generic = runner.RunResult(False, returncode=139, seconds=0.3, stage="run", limit="sandbox")
    assert generic.summary() == "run stopped by a sandbox limit after 0.30s"
    plain = runner.RunResult(False, returncode=1, seconds=0.5, stage="run")
    assert plain.summary() == "run failed (exit 1) in 0.50s"


def test_sandbox_problem_from():
    hint = runner.BUILD_HINT
    assert runner.sandbox_problem_from("/usr/bin/docker", 0, "") is None
    assert runner.sandbox_problem_from(None, 1, "") == (
        "Docker is not installed. Install Docker Desktop, OrbStack or Docker Engine, "
        f"then run: {hint}"
    )
    down = "failed to connect to the docker API at unix:///x; check if the daemon is running"
    assert runner.sandbox_problem_from("/usr/bin/docker", 1, down) == (
        "Docker is not running. Start it and restart js2cpp."
    )
    missing = "Error response from daemon: No such image: js2cpp-sandbox:1"
    assert runner.sandbox_problem_from("/usr/bin/docker", 1, missing) == (
        f"The sandbox image is missing. Run: {hint}"
    )
    denied = (
        "permission denied while trying to connect to the docker API at unix:///var/run/docker.sock"
    )
    assert runner.sandbox_problem_from("/usr/bin/docker", 1, denied) == (
        "Docker is installed but your user cannot use it. On Linux, run: "
        f"sudo usermod -aG docker $USER, log in again, then run: {hint}"
    )


def test_sandbox_problem_checks_image_once(monkeypatch):
    calls = []

    def fake_run(argv, **kwargs):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 0, "", "")

    runner.sandbox_problem.cache_clear()
    monkeypatch.setattr(runner.shutil, "which", lambda _: "/usr/bin/docker")
    monkeypatch.setattr(runner.subprocess, "run", fake_run)
    try:
        assert runner.sandbox_problem() is None
        assert runner.sandbox_problem() is None
        assert calls == [["/usr/bin/docker", "image", "inspect", runner.SANDBOX_IMAGE]]
    finally:
        runner.sandbox_problem.cache_clear()


def fake_docker(monkeypatch, *, returncode=0, files=None, raises=None, stderr=""):
    calls = []

    def fake_run(argv, **kwargs):
        calls.append(argv)
        if argv[:2] == ["docker", "kill"]:
            return subprocess.CompletedProcess(argv, 0, "", "")
        if raises:
            raise raises
        workdir = flag_values(argv, "-v")[0].rsplit(":", 1)[0]
        for name, text in (files or {}).items():
            Path(workdir, name).write_text(text)
        return subprocess.CompletedProcess(argv, returncode, "", stderr)

    monkeypatch.setattr(runner.subprocess, "run", fake_run)
    return calls


def exec_run(tmp_path):
    return runner._exec(
        ["./main"], stdin="", limits=runner.RUN_LIMITS, workdir=tmp_path, stage="run"
    )


def test_exec_reads_output_files_and_inner_time(monkeypatch, tmp_path):
    fake_docker(
        monkeypatch,
        files={".stdout": "x" * 30_000, ".stderr": "warn", ".ns": "250000000", ".rc": "0"},
    )
    res = exec_run(tmp_path)
    assert res.ok and res.returncode == 0 and res.stage == "run" and res.limit is None
    assert res.stdout.startswith("x" * runner.MAX_OUTPUT)
    assert res.stdout.endswith("[output truncated]")
    assert res.stderr == "warn"
    assert res.seconds == 0.25


def test_exec_reports_limit_and_falls_back_to_wall_time(monkeypatch, tmp_path):
    fake_docker(monkeypatch, returncode=124, files={".stdout": "partial", ".stderr": ""})
    res = exec_run(tmp_path)
    assert not res.ok and res.limit == "time" and res.stdout == "partial"
    assert 0 <= res.seconds < 5


def test_exec_uses_events_and_ignores_bad_inner_time(monkeypatch, tmp_path):
    fake_docker(
        monkeypatch,
        returncode=137,
        files={".stdout": "", ".rc": "137", ".ns": "-5", ".events": "memory.oom_kill 1\n"},
    )
    res = exec_run(tmp_path)
    assert res.limit == "memory" and 0 <= res.seconds < 5


def test_exec_program_exit_code_alone_is_not_a_limit(monkeypatch, tmp_path):
    fake_docker(monkeypatch, returncode=124, files={".stdout": "", ".rc": "124"})
    res = exec_run(tmp_path)
    assert res.limit is None and res.summary().startswith("run failed (exit 124)")


def test_exec_deleted_stdout_is_not_a_setup_error(monkeypatch, tmp_path):
    fake_docker(monkeypatch, returncode=0, files={".rc": "0"})
    res = exec_run(tmp_path)
    assert res.ok and res.stage == "run" and res.stdout == ""


def test_exec_setup_error_when_wrapper_never_ran(monkeypatch, tmp_path):
    fake_docker(monkeypatch, returncode=125, stderr="docker: Error response from daemon: boom")
    res = exec_run(tmp_path)
    assert not res.ok and res.stage == "setup" and "boom" in res.stderr


def test_exec_setup_error_without_docker(monkeypatch, tmp_path):
    fake_docker(monkeypatch, raises=FileNotFoundError("docker"))
    res = exec_run(tmp_path)
    assert res.stage == "setup" and res.stderr.startswith("Docker is not installed.")


def test_exec_kills_container_when_docker_hangs(monkeypatch, tmp_path):
    calls = fake_docker(monkeypatch, raises=subprocess.TimeoutExpired("docker", 40))
    res = exec_run(tmp_path)
    assert res.stage == "setup" and res.stderr == "The sandbox did not respond."
    name = flag_values(calls[0], "--name")[0]
    assert re.fullmatch(r"js2cpp-[0-9a-f]{32}", name)
    assert calls[1] == ["docker", "kill", name]
