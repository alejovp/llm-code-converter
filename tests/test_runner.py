import pytest

from js2cpp import runner

needs_cxx = pytest.mark.skipif(runner.find_cxx() is None, reason="no C++ compiler")
needs_js = pytest.mark.skipif(runner.find_js_runtime() is None, reason="no node/bun")

JS = 'const xs=[1,2,3]; console.log(xs.map(x=>x*2).join(","));'
CPP = """#include <iostream>
#include <vector>
int main(){ std::vector<int> xs{1,2,3}; for(size_t i=0;i<xs.size();++i){ if(i) std::cout<<','; std::cout<<xs[i]*2; } std::cout<<'\\n'; }
"""


@needs_js
def test_run_js():
    res = runner.run_js(JS)
    assert res.ok and res.stdout.strip() == "2,4,6"


@needs_cxx
def test_compile_and_run_cpp():
    comp, res = runner.run_cpp(CPP)
    assert comp.ok and res is not None and res.ok and res.stdout.strip() == "2,4,6"


@needs_cxx
def test_compile_error_reported():
    comp, res = runner.run_cpp("int main() { return nope; }")
    assert not comp.ok and res is None and "nope" in comp.stderr


@needs_cxx
def test_timeout():
    _, res = runner.run_cpp("int main(){ for(;;){} }", timeout=1)
    assert res is not None and not res.ok and "Timed out" in res.stderr


@needs_cxx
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


@needs_cxx
def test_cpp_run_reads_stdin_and_is_fast():
    src = "#include <iostream>\nint main(){ int a, b; std::cin >> a >> b; std::cout << a + b << '\\n'; }\n"
    comp, res = runner.run_cpp(src, stdin="2 3\n")
    assert comp.ok and res is not None and res.ok and res.stdout.strip() == "5"
    assert res.seconds < 0.1
