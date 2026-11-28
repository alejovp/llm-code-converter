import itertools
import re
import sys
import time
import types
from types import SimpleNamespace as NS

import gradio as gr
import pytest

from js2cpp import app, limits, runner
from js2cpp.app import (
    BODY_SIZE,
    BUSY_STATES,
    CODE_SIZE,
    CONVERTING,
    DONE,
    FAILED,
    LOADING,
    MONO_FONTS,
    NO_CODE,
    SANS_FONTS,
    STOPPED,
    TITLE_SIZE,
    TOKENS,
    ControlStates,
    Verdict,
    build_css,
    build_theme,
    build_verdict,
    compile_and_run,
    control_states,
    control_updates,
    convert,
    error_verdict,
    example_code,
    finish,
    finish_convert,
    is_blank,
    launch_options,
    load_models,
    models_status,
    on_cpp_input,
    refresh_controls,
    start_convert,
    start_loading,
    start_run,
    stop_convert,
    verdict_html,
)

MODELS = [None, "", "gpt-x"]
TEXTS = [None, "", "  \n", "x"]


def expected_states(model, js, cpp, busy):
    model_selected = model == "gpt-x"
    js_filled = js == "x"
    cpp_filled = cpp == "x"
    idle = busy == "none"
    return ControlStates(
        convert=model_selected and js_filled and idle,
        stop=busy == "converting",
        run=cpp_filled and idle,
        run_label="Running…" if busy == "running" else "Compile & run",
        selectors=idle,
        examples=idle,
    )


def test_busy_states():
    assert BUSY_STATES == ("none", "loading", "converting", "running")


def test_is_blank():
    assert is_blank(None)
    assert is_blank("")
    assert is_blank("  \n\t")
    assert not is_blank("x")
    assert not is_blank("  x  ")


def test_control_states_every_combination():
    combos = list(itertools.product(MODELS, TEXTS, TEXTS, BUSY_STATES))
    assert len(combos) == 192
    for model, js, cpp, busy in combos:
        assert control_states(model, js, cpp, busy) == expected_states(model, js, cpp, busy), (
            model,
            js,
            cpp,
            busy,
        )


def test_control_states_missing_busy_means_none():
    assert control_states("gpt-x", "x", "x", None) == expected_states("gpt-x", "x", "x", "none")


def test_control_updates_order_and_values():
    states = ControlStates(
        convert=True, stop=False, run=False, run_label="Running…", selectors=False, examples=False
    )
    updates = control_updates(states)
    assert len(updates) == 5
    convert, stop, run, provider, model = updates
    assert convert["interactive"] is True
    assert stop["interactive"] is False
    assert run["interactive"] is False
    assert run["value"] == "Running…"
    assert provider["interactive"] is False
    assert model["interactive"] is False
    for update in updates:
        assert update["__type__"] == "update"
        assert "visible" not in update


@pytest.fixture(autouse=True)
def sandbox_ready(monkeypatch):
    monkeypatch.setattr(runner, "sandbox_problem", lambda: None)


REAL_CLAIM = limits.claim


@pytest.fixture(autouse=True)
def fresh_limits(monkeypatch):
    monkeypatch.delenv("HOST", raising=False)
    monkeypatch.setattr(limits, "claim", lambda action, session, now: True)
    limits.reset()
    yield
    limits.reset()


@pytest.fixture
def real_claim(monkeypatch):
    monkeypatch.setattr(limits, "claim", REAL_CLAIM)


SETUP = runner.RunResult(False, stderr="Docker is not running.", stage="setup")


@pytest.mark.parametrize(
    ("comp", "cpp_res", "js_res"),
    [
        (SETUP, None, None),
        (runner.RunResult(True, stage="compile"), SETUP, runner.RunResult(True, stdout="1")),
        (runner.RunResult(True, stage="compile"), runner.RunResult(True, stdout="1"), SETUP),
    ],
)
def test_verdict_sandbox_unavailable(comp, cpp_res, js_res):
    assert build_verdict(comp, cpp_res, js_res) == Verdict(
        "warn", "Sandbox unavailable", "Docker is not running."
    )


def test_build_ui_hides_run_when_sandbox_unavailable(monkeypatch):
    monkeypatch.setattr(app, "list_models", lambda _: pytest.fail("list_models called"))
    monkeypatch.setattr(runner, "execution_allowed", lambda: True)
    monkeypatch.setattr(runner, "sandbox_problem", lambda: "Docker is not running.")
    run_btn = next(
        b for b in walk(app.build_ui()) if isinstance(b, gr.Button) and b.value == "Compile & run"
    )
    assert run_btn.visible is False


def test_build_ui_shows_run_when_sandbox_ready(monkeypatch):
    monkeypatch.setattr(app, "list_models", lambda _: pytest.fail("list_models called"))
    monkeypatch.setattr(runner, "execution_allowed", lambda: True)
    run_btn = next(
        b for b in walk(app.build_ui()) if isinstance(b, gr.Button) and b.value == "Compile & run"
    )
    assert run_btn.visible is True


@pytest.mark.parametrize(("problem", "printed"), [("No Docker.", True), (None, False)])
def test_main_prints_sandbox_problem(monkeypatch, capsys, problem, printed):
    launched = []
    monkeypatch.setattr(runner, "execution_allowed", lambda: True)
    monkeypatch.setattr(runner, "sandbox_problem", lambda: problem)
    monkeypatch.setattr(
        app,
        "build_ui",
        lambda: NS(queue=lambda: NS(launch=lambda **kw: launched.append(kw))),
    )
    app.main()
    out = capsys.readouterr().out
    assert ("Compile & run is disabled: No Docker." in out) is printed
    assert len(launched) == 1


COMPILE_FAILED = (
    "See the compiler output. Paste the error into Extra instructions and convert again, "
    "or try another model."
)
EMOJI = re.compile("[\U0001f000-\U0001faff\u2600-\u27bf\ufe0f]")


def ok_compile():
    return runner.RunResult(True, seconds=1.234, stage="compile")


def run_ok(stdout="1\n", seconds=0.1234):
    return runner.RunResult(True, stdout=stdout, returncode=0, seconds=seconds)


def run_failed(stderr="", stdout=""):
    return runner.RunResult(False, stdout=stdout, stderr=stderr, returncode=1, seconds=0.5)


def test_verdict_cpp_did_not_compile():
    comp = runner.RunResult(False, stderr="error: x", returncode=1, stage="compile")
    assert build_verdict(comp, None, run_ok()) == Verdict(
        "differ", "C++ didn't compile", COMPILE_FAILED
    )


def test_verdict_javascript_blank():
    assert build_verdict(ok_compile(), run_ok(), None) == Verdict(
        "warn", "Couldn't run the JavaScript to compare", "The JavaScript editor is empty."
    )


def test_verdict_javascript_failed_keeps_first_five_lines():
    stderr = "\n".join(f"line {i}" for i in range(1, 9)) + "\n"
    verdict = build_verdict(ok_compile(), run_ok(), run_failed(stderr=stderr))
    assert verdict.outcome == "warn"
    assert verdict.headline == "Couldn't run the JavaScript to compare"
    assert verdict.detail == "line 1\nline 2\nline 3\nline 4\nline 5"


def test_verdict_javascript_failed_without_stderr_uses_summary():
    js_res = run_failed(stderr="  \n")
    verdict = build_verdict(ok_compile(), run_ok(), js_res)
    assert verdict == Verdict("warn", "Couldn't run the JavaScript to compare", js_res.summary())


def test_verdict_cpp_crashed():
    assert build_verdict(ok_compile(), run_failed(stdout="1\n"), run_ok()) == Verdict(
        "differ", "C++ compiled but crashed or failed", "See the C++ output."
    )


def test_verdict_outputs_match_with_times():
    verdict = build_verdict(
        ok_compile(), run_ok("1  \n", seconds=0.0041), run_ok("1\n", seconds=0.1234)
    )
    assert verdict == Verdict("agree", "Outputs match", "JS 0.123s, C++ 0.004s, compile 1.2s")


def test_verdict_outputs_differ():
    assert build_verdict(ok_compile(), run_ok("2\n"), run_ok("1\n")) == Verdict(
        "differ", "Outputs differ", "Compare the two output panels below."
    )


def test_verdict_precedence():
    comp_failed = runner.RunResult(False, returncode=1, stage="compile")
    assert build_verdict(comp_failed, None, None).headline == "C++ didn't compile"
    assert build_verdict(ok_compile(), run_failed(), None).detail == (
        "The JavaScript editor is empty."
    )
    js_failed = build_verdict(ok_compile(), run_failed(), run_failed(stderr="boom"))
    assert (js_failed.outcome, js_failed.detail) == ("warn", "boom")
    crashed = build_verdict(ok_compile(), run_failed(stdout="1\n"), run_ok("1\n"))
    assert crashed.headline == "C++ compiled but crashed or failed"


def test_error_verdict():
    assert error_verdict("disk full") == Verdict("warn", "Compile & run failed", "disk full")


def test_verdict_html_marker_per_outcome():
    for outcome in ("agree", "differ", "warn"):
        html = verdict_html(Verdict(outcome, "Head", "Detail"))
        assert f'data-outcome="{outcome}"' in html
        assert f"j2c-verdict-{outcome}" in html
        assert "Head" in html
        assert "Detail" in html


def test_verdict_html_escapes_markup():
    html = verdict_html(error_verdict("<b>&</b> 'x'"))
    assert "<b>" not in html
    assert "&lt;b&gt;&amp;&lt;/b&gt;" in html


def test_verdict_html_none_is_empty():
    assert verdict_html(None) == ""


def test_verdicts_have_no_middle_dot_or_emoji():
    comp_failed = runner.RunResult(False, returncode=1, stage="compile")
    verdicts = [
        build_verdict(comp_failed, None, run_ok()),
        build_verdict(ok_compile(), run_ok(), None),
        build_verdict(ok_compile(), run_ok(), run_failed(stderr="boom")),
        build_verdict(ok_compile(), run_ok(), run_failed()),
        build_verdict(ok_compile(), run_failed(), run_ok()),
        build_verdict(ok_compile(), run_ok(), run_ok()),
        build_verdict(ok_compile(), run_ok("2\n"), run_ok()),
        error_verdict("oops"),
    ]
    for verdict in verdicts:
        for text in (verdict.headline, verdict.detail, verdict_html(verdict)):
            assert "·" not in text
            assert not EMOJI.search(text), text


SPEC_TOKENS = {
    "js": ("#F7DF1E", "#F7DF1E"),
    "cpp": ("#00599C", "#4A9FE0"),
    "ink": ("#1E2329", "#E6E9ED"),
    "paper": ("#F6F7F9", "#15181C"),
    "line": ("#D5DAE1", "#2E343B"),
    "agree": ("#1F7A45", "#4CC38A"),
    "differ": ("#B3261E", "#F2786D"),
    "warn": ("#B26A00", "#F0B357"),
    "warn-text": ("#8A5200", "#F0B357"),
    "agree-tint": ("#E9F2EC", "#1D322C"),
    "differ-tint": ("#F7E9E8", "#362628"),
    "warn-tint": ("#F7F0E6", "#362F25"),
    "convert-text": ("#FFFFFF", "#15181C"),
}

STRIP_CONTRAST = [
    (0, "agree", "agree", 4.68, 13.84),
    (0, "differ", "differ", 5.53, 13.39),
    (0, "warn", "warn-text", 5.65, 13.98),
    (1, "agree", "agree", 6.14, 11.16),
    (1, "differ", "differ", 5.25, 11.77),
    (1, "warn", "warn-text", 7.10, 10.84),
]


def luminance(hex_color):
    channels = [int(hex_color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(a, b):
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def test_tokens_match_spec():
    assert TOKENS == SPEC_TOKENS


def test_verdict_strip_contrast():
    for theme, outcome, headline, headline_ratio, detail_ratio in STRIP_CONTRAST:
        tint = TOKENS[f"{outcome}-tint"][theme]
        head = contrast(TOKENS[headline][theme], tint)
        detail = contrast(TOKENS["ink"][theme], tint)
        assert head >= 4.5 and detail >= 4.5, (theme, outcome)
        assert round(head, 2) == headline_ratio, (theme, outcome, head)
        assert round(detail, 2) == detail_ratio, (theme, outcome, detail)


def test_convert_label_contrast():
    light = contrast(TOKENS["convert-text"][0], TOKENS["cpp"][0])
    dark = contrast(TOKENS["convert-text"][1], TOKENS["cpp"][1])
    assert (round(light, 2), round(dark, 2)) == (7.22, 6.21)
    assert light >= 4.5 and dark >= 4.5


def test_css_holds_tokens_layout_and_no_external_fonts():
    css = build_css(TOKENS)
    light, dark = css.split(".dark", 1)
    for name, (light_value, dark_value) in TOKENS.items():
        assert f"--j2c-{name}: {light_value};" in light
        assert f"--j2c-{name}: {dark_value};" in dark
    assert "max-width: 1200px" in css
    assert "@media (min-width: 480px)" in css
    assert "@media (max-width: 479px)" in css
    for forbidden in ("@import", "url(", "fonts.googleapis", "·"):
        assert forbidden not in css


def test_css_fixes_container_width_whatever_the_content():
    css = build_css(TOKENS)
    rules = re.findall(r"(?m)^\.gradio-container \{([^}]*)\}", css)
    assert len(rules) == 1
    props = {
        name.strip(): value.strip()
        for name, value in (decl.split(":", 1) for decl in rules[0].split(";") if decl.strip())
    }
    assert props["width"].startswith("100%")
    assert props["max-width"] == "1200px !important"
    assert props["margin"].startswith("0 auto")


def test_css_sizes_examples_row_items_to_their_content():
    css = build_css(TOKENS)
    assert ".j2c-examples > * { flex: 0 0 auto !important; width: auto !important; }" in css


def test_css_pins_editor_height_to_22_lines():
    css = build_css(TOKENS)
    height = "calc(22 * 1.4 * 13px + 10px)"
    assert app.EDITOR_HEIGHT == height
    rule = re.search(r"\.j2c-editors \.cm-scroller \{([^}]*)\}", css).group(1)
    assert "line-height: 1.4" in rule
    for prop in ("height", "min-height", "max-height"):
        assert f" {prop}: {height} !important;" in f" {rule}"


def test_css_keeps_editor_and_output_content_from_widening_the_page():
    css = build_css(TOKENS)
    rule = re.search(r"([^{}]*)\{ contain: inline-size; \}", css).group(1)
    selectors = {s.strip() for s in rule.split(",")}
    assert selectors == {
        ".j2c-editors .j2c-js",
        ".j2c-editors .j2c-cpp",
        ".j2c-outputs .j2c-js",
        ".j2c-outputs .j2c-cpp",
    }


def test_css_hides_empty_verdict_area():
    css = build_css(TOKENS)
    assert ".j2c-verdict-area:not(:has(.j2c-verdict)) { display: none !important; }" in css
    assert ":empty" not in css


def test_css_uses_three_font_sizes():
    css = build_css(TOKENS)
    sizes = set(re.findall(r"font-size:\s*([^;}]+)", css))
    assert sizes <= {TITLE_SIZE, BODY_SIZE, CODE_SIZE}
    assert TITLE_SIZE in sizes and CODE_SIZE in sizes


def test_fonts_are_system_stacks():
    for stack in (SANS_FONTS, MONO_FONTS):
        assert stack and all(isinstance(font, str) for font in stack)
    assert SANS_FONTS[-1] == "sans-serif"
    assert MONO_FONTS[-1] == "monospace"


def test_theme_requests_no_font_files():
    theme = build_theme()
    assert isinstance(theme, gr.themes.Base)
    assert theme._stylesheets == []
    theme_css = theme._get_theme_css()
    for forbidden in ("@font-face", "@import", ".woff", "fonts.googleapis"):
        assert forbidden not in theme_css
    assert theme.button_primary_background_fill == TOKENS["cpp"][0]
    assert theme.button_primary_background_fill_dark == TOKENS["cpp"][1]
    assert theme.button_primary_text_color == TOKENS["convert-text"][0]
    assert theme.button_primary_text_color_dark == TOKENS["convert-text"][1]
    assert theme.body_background_fill == TOKENS["paper"][0]
    assert theme.body_background_fill_dark == TOKENS["paper"][1]


def test_launch_options_defaults(monkeypatch):
    monkeypatch.delenv("HOST", raising=False)
    monkeypatch.delenv("PORT", raising=False)
    options = launch_options()
    assert options["server_name"] == "127.0.0.1"
    assert options["server_port"] == 7860
    assert options["css"] == build_css(TOKENS)
    assert isinstance(options["theme"], gr.themes.Base)


def test_launch_options_reads_env(monkeypatch):
    monkeypatch.setenv("HOST", "0.0.0.0")
    monkeypatch.setenv("PORT", "7872")
    options = launch_options()
    assert (options["server_name"], options["server_port"]) == ("0.0.0.0", 7872)


def test_status_texts_match_spec():
    assert LOADING == "Loading models…"
    assert CONVERTING == "Converting…"
    assert DONE.format(model="gpt-x") == "Done with `gpt-x`. Hit Compile & run to verify it."
    assert NO_CODE == "The model returned no code. Try another model."
    assert STOPPED == "Conversion stopped."
    assert FAILED == "Conversion failed."
    for text in (LOADING, CONVERTING, DONE, NO_CODE, STOPPED, FAILED):
        assert "·" not in text
        assert "**" not in text
        assert not EMOJI.search(text)


def test_models_status_success_appends_count():
    assert models_status("**P** ready.", ["a", "b", "c"], None) == (
        "**P** ready. 3 models available."
    )


def test_models_status_failure_keeps_warning():
    warning = "Couldn't list models (boom)."
    assert models_status("**P** ready.", [], warning) == f"**P** ready.\n\n_{warning}_"


def test_example_code_only_when_idle():
    name = next(iter(app.EXAMPLES))
    assert example_code(name, "none") == app.EXAMPLES[name]
    assert example_code(name, None) == app.EXAMPLES[name]
    for busy in ("loading", "converting", "running"):
        assert example_code(name, busy) is None


def unpack_models_result(result):
    status, busy, convert, stop, run, provider, model = result
    return status, busy, (convert, stop, run, provider, model)


def test_start_loading_disables_everything(monkeypatch):
    monkeypatch.setattr(app, "list_models", lambda _: pytest.fail("list_models called"))
    status, busy, controls = unpack_models_result(start_loading("x", "x"))
    assert status == LOADING
    assert busy == "loading"
    for update in controls:
        assert update["interactive"] is False
    model = controls[4]
    assert model["choices"] == []
    assert model["value"] is None
    assert controls[2]["value"] == "Compile & run"


def test_load_models_success_selects_first(monkeypatch):
    monkeypatch.setattr(app, "list_models", lambda _: (["m1", "m2"], None))
    status, busy, controls = unpack_models_result(load_models("ollama", "x", "x"))
    expected_text = app.get_provider("ollama").status_text()
    assert status == f"{expected_text} 2 models available."
    assert busy == "none"
    convert, stop, run, provider, model = controls
    assert model["choices"] == ["m1", "m2"]
    assert model["value"] == "m1"
    assert convert["interactive"] is True
    assert stop["interactive"] is False
    assert run["interactive"] is True
    assert provider["interactive"] is True
    assert model["interactive"] is True


def test_load_models_success_respects_blank_code(monkeypatch):
    monkeypatch.setattr(app, "list_models", lambda _: (["m1"], None))
    _, _, controls = unpack_models_result(load_models("ollama", None, "  "))
    assert controls[0]["interactive"] is False
    assert controls[2]["interactive"] is False


def test_load_models_failure_unlocks_selectors(monkeypatch):
    warning = "Couldn't list models (boom)."
    monkeypatch.setattr(app, "list_models", lambda _: ([], warning))
    status, busy, controls = unpack_models_result(load_models("ollama", "x", "x"))
    assert status == f"{app.get_provider('ollama').status_text()}\n\n_{warning}_"
    assert busy == "none"
    convert, stop, run, provider, model = controls
    assert model["choices"] == []
    assert model["value"] is None
    assert convert["interactive"] is False
    assert stop["interactive"] is False
    assert run["interactive"] is True
    assert provider["interactive"] is True
    assert model["interactive"] is True


SKIP = {"__type__": "update"}
CPP_PIECES = ["```cpp\n#include <iostream>\n", "int main() {", " return 0; }\n```"]


def make_fake_openai(pieces, error=None):
    class FakeOpenAI:
        def __init__(self, **kwargs):
            self.chat = NS(completions=NS(create=self._create))

        def _create(self, **kwargs):
            yield NS(choices=[])
            for piece in pieces:
                yield NS(choices=[NS(delta=NS(content=piece))])
            if error is not None:
                raise error

    return FakeOpenAI


@pytest.fixture
def fake_stream(monkeypatch):
    def install(pieces, error=None):
        fake = types.SimpleNamespace(OpenAI=make_fake_openai(pieces, error))
        monkeypatch.setitem(sys.modules, "openai", fake)
        monkeypatch.setenv("GROQ_API_KEY", "test")

    return install


def run_convert(model="gpt-x", js="console.log(1)"):
    return convert("groq", model, js, "c++20", 0.2, "")


def interactive(controls):
    return [update["interactive"] for update in controls]


def test_start_convert_clears_verdict_and_enables_only_stop():
    result = start_convert("gpt-x", "x", "x")
    verdict, status, busy, stop_requested, *controls = result
    assert verdict == ""
    assert status == CONVERTING
    assert busy == "converting"
    assert stop_requested is False
    assert interactive(controls) == [False, True, False, False, False]
    assert controls[2]["value"] == "Compile & run"


def test_convert_streams_without_touching_controls(fake_stream):
    fake_stream(CPP_PIECES)
    results = list(run_convert())
    assert all(len(item) == 3 + len(CONTROL_NAMES) for item in results)
    for _cpp, status, busy, *controls in results[:-1]:
        assert status == SKIP
        assert busy == SKIP
        assert controls == [SKIP] * 5
    assert len(results) == len(CPP_PIECES) + 2
    cpp, status, busy, *controls = results[-1]
    assert cpp == "#include <iostream>\nint main() { return 0; }\n"
    assert status == DONE.format(model="gpt-x")
    assert busy == "none"
    assert interactive(controls) == [True, False, True, True, True]


def test_convert_without_code_reports_no_code(fake_stream):
    fake_stream(["```cpp\n"])
    cpp, status, busy, *controls = list(run_convert())[-1]
    assert cpp == ""
    assert status == NO_CODE
    assert busy == "none"
    assert interactive(controls) == [True, False, False, True, True]


def test_convert_keeps_streamed_cpp_when_a_partial_reply_extracts_to_nothing(fake_stream):
    fake_stream(["```\nint a;\n```\n", "\n```cpp\n", "int b;\n"])
    results = list(run_convert())
    assert [item[0] for item in results] == ["", "int a;\n", SKIP, "int b;\n", "int b;\n"]
    assert results[-1][1] == DONE.format(model="gpt-x")


def test_convert_stopped_after_empty_extraction_leaves_last_code_shown(fake_stream):
    fake_stream(["int main() { return 0; }\n", "```"])
    gen = run_convert()
    streamed = [next(gen)[0] for _ in range(3)]
    gen.close()
    assert streamed == ["", "int main() { return 0; }\n", SKIP]


def test_convert_ending_with_empty_extraction_clears_cpp_and_reports_no_code(fake_stream):
    fake_stream(["int main() { return 0; }\n", "```"])
    cpp, status, busy, *controls = list(run_convert())[-1]
    assert cpp == ""
    assert status == NO_CODE
    assert busy == "none"
    assert interactive(controls) == [True, False, False, True, True]


def test_convert_error_after_empty_extraction_keeps_code_shown(fake_stream):
    fake_stream(["int main() { return 0; }\n", "```"], RuntimeError("boom"))
    results = []
    with pytest.raises(gr.Error, match="boom"):
        for item in run_convert():
            results.append(item)
    cpp, status, busy, *controls = results[-1]
    assert cpp == "int main() { return 0; }\n"
    assert status == FAILED
    assert interactive(controls) == [True, False, True, True, True]


def test_convert_error_restores_controls_then_raises(fake_stream):
    fake_stream(CPP_PIECES[:1], RuntimeError("429 - Provider returned error"))
    gen = run_convert()
    results = []
    with pytest.raises(gr.Error, match="429 - Provider returned error"):
        for item in gen:
            results.append(item)
    cpp, status, busy, *controls = results[-1]
    assert cpp == "#include <iostream>\n"
    assert status == FAILED
    assert busy == "none"
    assert interactive(controls) == [True, False, True, True, True]


def test_convert_without_model_restores_controls_then_raises(fake_stream):
    fake_stream(CPP_PIECES)
    results = []
    with pytest.raises(gr.Error):
        for item in run_convert(model=None):
            results.append(item)
    cpp, status, busy, *controls = results[-1]
    assert status == FAILED
    assert busy == "none"
    assert interactive(controls) == [False, False, False, True, True]


def test_stop_convert_only_records_the_request_and_disables_stop():
    stop_requested, stop_btn = stop_convert()
    assert stop_requested is True
    assert stop_btn["interactive"] is False


def test_finish_convert_after_stop_shows_stopped_and_restores_controls():
    result = finish_convert("gpt-x", "x", "int main() {}", True)
    assert len(result) == 3 + len(CONTROL_NAMES)
    status, stop_requested, busy, *controls = result
    assert status == STOPPED
    assert stop_requested is False
    assert busy == "none"
    assert interactive(controls) == [True, False, True, True, True]
    assert "int main() {}" not in result


def test_finish_convert_without_stop_keeps_status():
    status, stop_requested, busy, *controls = finish_convert("gpt-x", "  ", "", False)
    assert status == SKIP
    assert stop_requested is False
    assert busy == "none"
    assert interactive(controls) == [False, False, False, True, True]


def test_finish_convert_missing_flag_keeps_status():
    status, *_ = finish_convert("gpt-x", "x", "x", None)
    assert status == SKIP


def test_finish_recomputes_from_live_values():
    busy, *controls = finish("gpt-x", "  ", "int main() {}")
    assert busy == "none"
    assert interactive(controls) == [False, False, True, True, True]
    assert controls[2]["value"] == "Compile & run"


def test_start_run_clears_outputs_and_locks_controls():
    result = start_run("gpt-x", "x", "x")
    assert len(result) == 9
    verdict, js_out, cpp_out, busy, *controls = result
    assert (verdict, js_out, cpp_out) == ("", "", "")
    assert busy == "running"
    assert interactive(controls) == [False, False, False, False, False]
    assert controls[2]["value"] == "Running…"


@pytest.fixture
def fake_runner(monkeypatch):
    calls = {"js": 0}

    def install(js_res=None, comp=None, cpp_res=None, error=None):
        def run_js(code, stdin=""):
            calls["js"] += 1
            if error:
                raise error
            return js_res

        def run_cpp(code, stdin="", std="c++20"):
            return comp or runner.RunResult(True, stage="compile", seconds=1.2), cpp_res

        monkeypatch.setattr(runner, "execution_allowed", lambda: True)
        monkeypatch.setattr(runner, "run_js", run_js)
        monkeypatch.setattr(runner, "run_cpp", run_cpp)
        return calls

    return install


def outcome_of(markup):
    return re.search(r'data-outcome="(\w+)"', markup).group(1)


def test_compile_and_run_match_gives_agree_verdict(fake_runner):
    fake_runner(
        js_res=runner.RunResult(True, stdout="42\n", seconds=0.123),
        cpp_res=runner.RunResult(True, stdout="42", seconds=0.004),
    )
    verdict, js_out, cpp_out = compile_and_run("console.log(42)", "int main() {}", "c++20", "")
    assert outcome_of(verdict) == "agree"
    assert "Outputs match" in verdict
    assert "42" in js_out
    assert "42" in cpp_out


def test_compile_and_run_mismatch_gives_differ_verdict(fake_runner):
    fake_runner(
        js_res=runner.RunResult(True, stdout="42\n"),
        cpp_res=runner.RunResult(True, stdout="41\n"),
    )
    verdict, _js_out, _cpp_out = compile_and_run("console.log(42)", "int main() {}", "c++20", "")
    assert outcome_of(verdict) == "differ"
    assert "Outputs differ" in verdict


def test_compile_and_run_compile_error_shows_compiler_output(fake_runner):
    fake_runner(
        js_res=runner.RunResult(True, stdout="42\n"),
        comp=runner.RunResult(False, stderr="main.cpp:1: error", stage="compile"),
        cpp_res=None,
    )
    verdict, _js_out, cpp_out = compile_and_run("console.log(42)", "int main(", "c++20", "")
    assert outcome_of(verdict) == "differ"
    assert "C++ didn&#x27;t compile" in verdict
    assert "main.cpp:1: error" in cpp_out


def test_compile_and_run_blank_js_skips_run_js(fake_runner):
    calls = fake_runner(cpp_res=runner.RunResult(True, stdout="1"))
    verdict, js_out, _cpp_out = compile_and_run("  \n", "int main() {}", "c++20", "")
    assert calls["js"] == 0
    assert outcome_of(verdict) == "warn"
    assert "The JavaScript editor is empty." in verdict
    assert js_out == ""


def test_compile_and_run_unexpected_error_gives_warn_verdict(fake_runner):
    fake_runner(error=OSError("disk <full>"))
    verdict, js_out, cpp_out = compile_and_run("console.log(1)", "int main() {}", "c++20", None)
    assert outcome_of(verdict) == "warn"
    assert "Compile &amp; run failed" in verdict
    assert "disk &lt;full&gt;" in verdict
    assert (js_out, cpp_out) == ("", "")


def test_compile_and_run_disabled_execution_raises(monkeypatch):
    monkeypatch.setattr(runner, "execution_allowed", lambda: False)
    with pytest.raises(gr.Error, match="Execution is disabled"):
        compile_and_run("x", "int main() {}", "c++20", "")


def test_on_cpp_input_clears_verdict_and_recomputes_controls():
    result = on_cpp_input("gpt-x", "x", "", "none")
    assert len(result) == 6
    verdict, *controls = result
    assert verdict == ""
    assert interactive(controls) == [True, False, False, True, True]


def test_on_cpp_input_respects_busy():
    verdict, *controls = on_cpp_input("gpt-x", "x", "int main() {}", "converting")
    assert verdict == ""
    assert interactive(controls) == [False, True, False, False, False]


def test_controls_keep_stop_disabled_after_stop_request():
    verdict, *controls = on_cpp_input("gpt-x", "x", "x", "converting", True)
    assert interactive(controls) == [False, False, False, False, False]
    assert interactive(refresh_controls("gpt-x", "x", "x", "converting", True)) == [False] * 5
    assert interactive(refresh_controls("gpt-x", "x", "x", "none", True)) == [
        True,
        False,
        True,
        True,
        True,
    ]


def test_refresh_controls_respects_busy():
    assert interactive(refresh_controls("gpt-x", "x", "x", "none")) == [
        True,
        False,
        True,
        True,
        True,
    ]
    running = refresh_controls("gpt-x", "x", "x", "running")
    assert interactive(running) == [False, False, False, False, False]
    assert running[2]["value"] == "Running…"
    assert interactive(refresh_controls(None, "x", "", None)) == [False, False, False, True, True]


def walk(block):
    yield block
    for child in getattr(block, "children", None) or []:
        yield from walk(child)


def has_class(block, name):
    return name in (getattr(block, "elem_classes", None) or [])


@pytest.fixture
def ui(monkeypatch):
    monkeypatch.setattr(app, "list_models", lambda _: pytest.fail("list_models called"))
    demo = app.build_ui()
    return demo, list(walk(demo))


def first(blocks, predicate):
    return next(i for i, b in enumerate(blocks) if predicate(b))


def test_build_ui_returns_blocks_without_network(ui):
    demo, _ = ui
    assert isinstance(demo, gr.Blocks)


def test_build_ui_page_order(ui):
    _, blocks = ui
    order = [
        first(blocks, lambda b: has_class(b, "j2c-header")),
        first(blocks, lambda b: isinstance(b, gr.Markdown) and b.value == LOADING),
        first(blocks, lambda b: has_class(b, "j2c-editors")),
        first(blocks, lambda b: has_class(b, "j2c-examples")),
        first(blocks, lambda b: isinstance(b, gr.Accordion) and b.label == "Options"),
        first(blocks, lambda b: has_class(b, "j2c-actions")),
        first(blocks, lambda b: isinstance(b, gr.HTML) and has_class(b, "j2c-verdict-area")),
        first(blocks, lambda b: has_class(b, "j2c-outputs")),
    ]
    assert order == sorted(order)


def test_build_ui_header_texts_and_selectors(ui):
    _, blocks = ui
    header = next(b for b in blocks if has_class(b, "j2c-header"))
    inside = list(walk(header))
    texts = " ".join(b.value for b in inside if isinstance(b, gr.Markdown))
    assert "# JavaScript → C++" in texts
    assert "Pick a free model, convert, then run both programs to check they agree." in texts
    assert any(has_class(b, "j2c-title") for b in inside)
    dropdowns = [b for b in inside if isinstance(b, gr.Dropdown)]
    assert [d.label for d in dropdowns] == ["Provider", "Model"]
    assert all(d.interactive is False for d in dropdowns)
    assert dropdowns[1].value in (None, "", [])


def test_build_ui_fixed_heights(ui):
    _, blocks = ui
    codes = [b for b in blocks if isinstance(b, gr.Code)]
    assert [c.label for c in codes] == ["JavaScript", "C++"]
    assert all(c.lines == 22 and c.max_lines == 22 for c in codes)
    outputs = next(b for b in blocks if has_class(b, "j2c-outputs"))
    boxes = [b for b in walk(outputs) if isinstance(b, gr.Textbox)]
    assert [b.label for b in boxes] == ["JavaScript output", "C++ output"]
    assert all(b.lines == 12 and b.max_lines == 12 for b in boxes)
    assert [has_class(b, "j2c-js") for b in codes + boxes] == [True, False, True, False]
    assert [has_class(b, "j2c-cpp") for b in codes + boxes] == [False, True, False, True]


def test_build_ui_buttons(ui, monkeypatch):
    _, blocks = ui
    actions = next(b for b in blocks if has_class(b, "j2c-actions"))
    buttons = [b for b in walk(actions) if isinstance(b, gr.Button)]
    assert [b.value for b in buttons] == ["Convert", "Stop", "Compile & run"]
    assert [b.variant for b in buttons] == ["primary", "secondary", "secondary"]
    assert all(b.interactive is False for b in buttons)
    assert has_class(buttons[2], "j2c-run")
    assert buttons[2].visible == runner.execution_allowed()
    all_buttons = [b for b in blocks if isinstance(b, gr.Button)]
    assert [b for b in all_buttons if b.variant == "primary"] == [buttons[0]]
    assert not [b for b in all_buttons if b.variant == "stop"]


def test_build_ui_hides_run_when_execution_disabled(monkeypatch):
    monkeypatch.setattr(app, "list_models", lambda _: pytest.fail("list_models called"))
    monkeypatch.setattr(runner, "execution_allowed", lambda: False)
    run_btn = next(
        b for b in walk(app.build_ui()) if isinstance(b, gr.Button) and b.value == "Compile & run"
    )
    assert run_btn.visible is False


def test_build_ui_examples_and_options(ui):
    _, blocks = ui
    row = next(b for b in blocks if has_class(b, "j2c-examples"))
    buttons = [b for b in walk(row) if isinstance(b, gr.Button)]
    assert [b.value for b in buttons] == list(app.EXAMPLES)
    assert all(b.size == "sm" and b.variant == "secondary" for b in buttons)
    assert not any(isinstance(b, gr.Dataset) for b in blocks)
    options = next(b for b in blocks if isinstance(b, gr.Accordion))
    assert options.open is False
    verdict = next(b for b in blocks if isinstance(b, gr.HTML))
    assert verdict.value == ""


def test_example_update_skips_when_busy():
    name = next(iter(app.EXAMPLES))
    assert app.example_update(name, "none") == app.EXAMPLES[name]
    for busy in ("loading", "converting", "running"):
        assert app.example_update(name, busy) == gr.skip()


@pytest.fixture
def wired(ui):
    demo, blocks = ui
    by_label = {getattr(b, "label", None): b for b in blocks if not isinstance(b, gr.Button)}
    buttons = {b.value: b for b in blocks if isinstance(b, gr.Button)}
    status = next(b for b in blocks if isinstance(b, gr.Markdown) and b.value == LOADING)
    states = [b for b in demo.blocks.values() if isinstance(b, gr.State)]
    busy = next(b for b in states if b.value == "loading")
    stop_requested = next(b for b in states if b.value is False)
    verdict = next(b for b in blocks if isinstance(b, gr.HTML))
    c = {
        "provider": by_label["Provider"],
        "model": by_label["Model"],
        "status": status,
        "busy": busy,
        "stop_requested": stop_requested,
        "js_code": by_label["JavaScript"],
        "cpp_code": by_label["C++"],
        "std": by_label["C++ standard"],
        "temperature": by_label["Temperature"],
        "extra": by_label["Extra instructions"],
        "stdin": by_label["stdin for both programs"],
        "verdict": verdict,
        "js_out": by_label["JavaScript output"],
        "cpp_out": by_label["C++ output"],
        "convert_btn": buttons["Convert"],
        "stop_btn": buttons["Stop"],
        "run_btn": buttons["Compile & run"],
    }
    ids = {name: block._id for name, block in c.items()}
    return demo, ids, buttons


def deps_of(demo, fn):
    return [d for d in demo.config["dependencies"] if demo.fns[d["id"]].fn is fn]


def dep_of(demo, fn):
    found = deps_of(demo, fn)
    assert len(found) == 1
    return found[0]


def ids_of(ids, *names):
    return [ids[name] for name in names]


CONTROL_NAMES = ("convert_btn", "stop_btn", "run_btn", "provider", "model")


def test_wiring_busy_state_starts_loading(wired):
    demo, ids, _ = wired
    assert demo.blocks[ids["busy"]].value == "loading"


def test_wiring_model_loading_chains(wired):
    demo, ids, _ = wired
    start = dep_of(demo, app.start_loading)
    assert start["targets"] == [(ids["provider"], "change")]
    assert start["queue"] is False
    assert start["inputs"] == ids_of(ids, "js_code", "cpp_code")
    assert start["outputs"] == ids_of(ids, "status", "busy", *CONTROL_NAMES)
    loads = deps_of(demo, app.load_models)
    assert len(loads) == 2
    on_load = next(d for d in loads if d["trigger_after"] is None)
    assert [event for _, event in on_load["targets"]] == ["load"]
    after_start = next(d for d in loads if d["trigger_after"] is not None)
    assert after_start["trigger_after"] == start["id"]
    assert after_start["trigger_only_on_success"] is False
    for dep in loads:
        assert dep["inputs"] == ids_of(ids, "provider", "js_code", "cpp_code")
        assert dep["outputs"] == ids_of(ids, "status", "busy", *CONTROL_NAMES)


def finish_after(demo, parent_id):
    return [d for d in deps_of(demo, app.finish) if d["trigger_after"] == parent_id]


def assert_finish_always_runs(demo, ids, parent_id):
    finishes = finish_after(demo, parent_id)
    assert {d["trigger_only_on_failure"] for d in finishes} == {False, True}
    for dep in finishes:
        assert dep["trigger_only_on_success"] is False
        assert dep["inputs"] == ids_of(ids, "model", "js_code", "cpp_code")
        assert dep["outputs"] == ids_of(ids, "busy", *CONTROL_NAMES)


def test_wiring_convert_chain(wired):
    demo, ids, _ = wired
    start = dep_of(demo, app.start_convert)
    assert start["targets"] == [(ids["convert_btn"], "click")]
    assert start["queue"] is True
    assert demo.fns[start["id"]].concurrency_limit is None
    assert start["trigger_mode"] == "once"
    assert start["inputs"] == ids_of(ids, "model", "js_code", "cpp_code", "extra")
    assert start["outputs"] == ids_of(
        ids, "verdict", "status", "busy", "stop_requested", *CONTROL_NAMES
    )
    work = dep_of(demo, app.convert)
    assert work["trigger_after"] == start["id"]
    assert work["trigger_only_on_success"] is True
    assert work["inputs"] == ids_of(
        ids, "provider", "model", "js_code", "std", "temperature", "extra"
    )
    assert work["outputs"] == ids_of(ids, "cpp_code", "status", "busy", *CONTROL_NAMES)
    assert finish_after(demo, work["id"]) == []
    finishes = [d for d in deps_of(demo, app.finish_convert) if d["trigger_after"] == work["id"]]
    assert {d["trigger_only_on_failure"] for d in finishes} == {False, True}
    for dep in finishes:
        assert dep["trigger_only_on_success"] is False
        assert dep["inputs"] == ids_of(ids, "model", "js_code", "cpp_code", "stop_requested")
        assert dep["outputs"] == ids_of(ids, "status", "stop_requested", "busy", *CONTROL_NAMES)


def test_wiring_stop_cancels_convert(wired):
    demo, ids, _ = wired
    work = dep_of(demo, app.convert)
    stop = dep_of(demo, app.stop_convert)
    assert stop["targets"] == [(ids["stop_btn"], "click")]
    assert stop["queue"] is False
    assert stop["inputs"] == []
    assert stop["outputs"] == ids_of(ids, "stop_requested", "stop_btn")
    cancellers = [d for d in demo.config["dependencies"] if work["id"] in d["cancels"]]
    assert cancellers
    assert all(d["targets"] == [(ids["stop_btn"], "click")] for d in cancellers)


def test_wiring_run_chain(wired):
    demo, ids, _ = wired
    start = dep_of(demo, app.start_run)
    assert start["targets"] == [(ids["run_btn"], "click")]
    assert start["queue"] is True
    assert demo.fns[start["id"]].concurrency_limit is None
    assert start["trigger_mode"] == "once"
    assert start["inputs"] == ids_of(ids, "model", "js_code", "cpp_code", "stdin")
    assert start["outputs"] == ids_of(ids, "verdict", "js_out", "cpp_out", "busy", *CONTROL_NAMES)
    work = dep_of(demo, app.compile_and_run)
    assert work["trigger_after"] == start["id"]
    assert work["trigger_only_on_success"] is True
    assert work["inputs"] == ids_of(ids, "js_code", "cpp_code", "std", "stdin")
    assert work["outputs"] == ids_of(ids, "verdict", "js_out", "cpp_out")
    assert_finish_always_runs(demo, ids, work["id"])


def test_wiring_cpp_uses_input_not_change(wired):
    demo, ids, _ = wired
    dep = dep_of(demo, app.on_cpp_input)
    assert dep["targets"] == [(ids["cpp_code"], "input")]
    assert dep["inputs"] == ids_of(ids, "model", "js_code", "cpp_code", "busy", "stop_requested")
    assert dep["outputs"] == ids_of(ids, "verdict", *CONTROL_NAMES)
    targets = [t for d in demo.config["dependencies"] for t in d["targets"]]
    assert (ids["cpp_code"], "change") not in targets


def test_wiring_refresh_on_js_and_model_change(wired):
    demo, ids, _ = wired
    deps = deps_of(demo, app.refresh_controls)
    targets = sorted(t for d in deps for t in d["targets"])
    assert targets == sorted([(ids["js_code"], "change"), (ids["model"], "change")])
    for dep in deps:
        assert dep["inputs"] == ids_of(
            ids, "model", "js_code", "cpp_code", "busy", "stop_requested"
        )
        assert dep["outputs"] == ids_of(ids, *CONTROL_NAMES)


def test_wiring_example_buttons(wired):
    demo, ids, buttons = wired
    for name, code in app.EXAMPLES.items():
        dep = next(
            d for d in demo.config["dependencies"] if d["targets"] == [(buttons[name]._id, "click")]
        )
        assert dep["queue"] is False
        assert dep["inputs"] == [ids["busy"]]
        assert dep["outputs"] == [ids["js_code"]]
        fn = demo.fns[dep["id"]].fn
        assert fn("none") == code
        assert fn("converting") == gr.skip()


def visitor_request(host="203.0.113.7", session="s1"):
    return NS(client=NS(host=host), session_hash=session)


def test_start_convert_refuses_oversized_javascript():
    with pytest.raises(gr.Error, match="JavaScript is too long: 20,001 characters"):
        start_convert("gpt-x", "x" * 20_001, "", "", visitor_request())
    assert limits.SLOTS["convert"].jobs == {}


def test_start_convert_refuses_oversized_extra_instructions():
    with pytest.raises(gr.Error, match="Extra instructions is too long"):
        start_convert("gpt-x", "x", "", "y" * 1_001, visitor_request())


@pytest.mark.parametrize(
    ("js", "cpp", "stdin", "field"),
    [
        ("x" * 20_001, "x", "", "JavaScript"),
        ("x", "x" * 100_001, "", "C++"),
        ("x", "x", "y" * 65_537, "stdin"),
    ],
)
def test_start_run_refuses_oversized_input(js, cpp, stdin, field):
    with pytest.raises(gr.Error, match=f"{re.escape(field)} is too long"):
        start_run("gpt-x", js, cpp, stdin, visitor_request())
    assert limits.SLOTS["run"].jobs == {}


def test_start_convert_refuses_when_site_busy():
    for i in range(24):
        limits.SLOTS["convert"].acquire(f"other{i}", f"visitor{i}", time.time())
    with pytest.raises(gr.Error, match=re.escape(limits.BUSY)):
        start_convert("gpt-x", "x", "", "", visitor_request())


def test_start_convert_hourly_limit_in_public_mode(monkeypatch):
    monkeypatch.setenv("HOST", "0.0.0.0")
    for i in range(20):
        start_convert("gpt-x", "x", "", "", visitor_request(session=f"s{i}"))
        finish_convert("gpt-x", "x", "", False, visitor_request(session=f"s{i}"))
    with pytest.raises(gr.Error, match="You've reached 20 conversions this hour"):
        start_convert("gpt-x", "x", "", "", visitor_request(session="s20"))
    start_convert("gpt-x", "x", "", "", visitor_request(host="198.51.100.9", session="s21"))


def test_start_and_finish_take_and_free_a_slot():
    start_convert("gpt-x", "x", "", "", visitor_request(session="c1"))
    assert "c1" in limits.SLOTS["convert"].jobs
    finish_convert("gpt-x", "x", "", False, visitor_request(session="c1"))
    assert "c1" not in limits.SLOTS["convert"].jobs
    start_run("gpt-x", "x", "int main(){}", "", visitor_request(session="r1"))
    assert "r1" in limits.SLOTS["run"].jobs
    finish("gpt-x", "x", "int main(){}", visitor_request(session="r1"))
    assert "r1" not in limits.SLOTS["run"].jobs


def test_start_without_request_uses_local_session():
    start_convert("gpt-x", "x", "x")
    assert "local" in limits.SLOTS["convert"].jobs


def test_convert_marks_reply_cut_at_length_limit(monkeypatch):
    def fake(provider_id, model, js_code, *, info=None, **kwargs):
        yield "```cpp\nint main(){}\n"
        info["finish_reason"] = "length"

    monkeypatch.setattr(app, "stream_conversion", fake)
    _cpp, status, *_ = list(run_convert())[-1]
    assert status == DONE.format(model="gpt-x") + f"\n\n_{limits.REPLY_CUT}_"


def test_convert_passes_reply_cap(monkeypatch):
    seen = {}

    def fake(provider_id, model, js_code, **kwargs):
        seen.update(kwargs)
        yield "int main(){}\n"

    monkeypatch.setattr(app, "stream_conversion", fake)
    list(run_convert())
    assert seen["max_tokens"] == limits.MAX_REPLY_TOKENS
    assert isinstance(seen["info"], dict)


class QuotaError(Exception):
    status_code = 429


def test_convert_maps_provider_429_to_quota_message(fake_stream):
    fake_stream(CPP_PIECES[:1], QuotaError("Error code: 429 - rate limited"))
    results = []
    expected = limits.quota_message(app.get_provider("groq").label)
    with pytest.raises(gr.Error, match=re.escape(expected)):
        for item in run_convert():
            results.append(item)
    assert results[-1][1] == FAILED


def test_wiring_work_steps_have_concurrency_limits(wired):
    demo, _, _ = wired
    fns = {f.fn: f for f in demo.fns.values()}
    assert (fns[app.convert].concurrency_limit, fns[app.convert].concurrency_id) == (4, "convert")
    run = fns[app.compile_and_run]
    assert (run.concurrency_limit, run.concurrency_id) == (2, "run")


@pytest.mark.parametrize(("host", "printed"), [("0.0.0.0", True), ("127.0.0.1", False)])
def test_main_prints_limits_in_public_mode(monkeypatch, capsys, host, printed):
    monkeypatch.setenv("HOST", host)
    monkeypatch.setattr(app, "build_ui", lambda: NS(queue=lambda: NS(launch=lambda **kw: None)))
    app.main()
    assert (limits.startup_summary() in capsys.readouterr().out) is printed


def provider_must_not_be_called(*args, **kwargs):
    pytest.fail("provider contacted")
    yield ""


def test_convert_without_admission_is_refused(real_claim, monkeypatch):
    monkeypatch.setattr(app, "stream_conversion", provider_must_not_be_called)
    results = []
    with pytest.raises(gr.Error, match=re.escape(limits.NOT_STARTED)):
        for item in convert("groq", "gpt-x", "console.log(1)", "c++20", 0.2, "", visitor_request()):
            results.append(item)
    assert results[-1][1] == FAILED


def test_convert_runs_once_per_admission_and_frees_the_slot(real_claim, monkeypatch):
    calls = []

    def fake(*args, **kwargs):
        calls.append(1)
        yield "int main(){}\n"

    monkeypatch.setattr(app, "stream_conversion", fake)
    request = visitor_request(session="c1")
    start_convert("gpt-x", "x", "", "", request)
    list(convert("groq", "gpt-x", "console.log(1)", "c++20", 0.2, "", request))
    assert calls == [1]
    assert "c1" not in limits.SLOTS["convert"].jobs
    with pytest.raises(gr.Error, match=re.escape(limits.NOT_STARTED)):
        list(convert("groq", "gpt-x", "console.log(1)", "c++20", 0.2, "", request))
    assert calls == [1]


def test_convert_closed_early_frees_the_slot(real_claim, monkeypatch):
    def fake(*args, **kwargs):
        yield "int a;\n"
        yield "int b;\n"

    monkeypatch.setattr(app, "stream_conversion", fake)
    request = visitor_request(session="c2")
    start_convert("gpt-x", "x", "", "", request)
    gen = convert("groq", "gpt-x", "console.log(1)", "c++20", 0.2, "", request)
    next(gen)
    next(gen)
    gen.close()
    assert "c2" not in limits.SLOTS["convert"].jobs


def test_convert_refuses_oversized_input_sent_directly(monkeypatch):
    monkeypatch.setattr(app, "stream_conversion", provider_must_not_be_called)
    with pytest.raises(gr.Error, match="JavaScript is too long"):
        list(convert("groq", "gpt-x", "x" * 20_001, "c++20", 0.2, "", visitor_request()))
    with pytest.raises(gr.Error, match="Extra instructions is too long"):
        list(convert("groq", "gpt-x", "x", "c++20", 0.2, "y" * 1_001, visitor_request()))


def test_compile_and_run_without_admission_is_refused(real_claim, fake_runner):
    calls = fake_runner(cpp_res=runner.RunResult(True, stdout="1"))
    with pytest.raises(gr.Error, match=re.escape(limits.NOT_STARTED)):
        compile_and_run("console.log(1)", "int main(){}", "c++20", "", visitor_request())
    assert calls["js"] == 0


def test_compile_and_run_refuses_oversized_input_sent_directly(fake_runner):
    calls = fake_runner(cpp_res=runner.RunResult(True, stdout="1"))
    with pytest.raises(gr.Error, match="stdin is too long"):
        compile_and_run("console.log(1)", "int main(){}", "c++20", "y" * 70_000, visitor_request())
    assert calls["js"] == 0


def test_compile_and_run_frees_the_slot(real_claim, fake_runner):
    fake_runner(
        js_res=runner.RunResult(True, stdout="1\n"), cpp_res=runner.RunResult(True, stdout="1")
    )
    request = visitor_request(session="r9")
    start_run("gpt-x", "x", "int main(){}", "", request)
    compile_and_run("console.log(1)", "int main(){}", "c++20", "", request)
    assert "r9" not in limits.SLOTS["run"].jobs


def test_wiring_convert_and_run_events_are_not_api_endpoints(wired):
    demo, _, _ = wired
    private = {
        app.start_convert,
        app.convert,
        app.finish_convert,
        app.start_run,
        app.compile_and_run,
        app.finish,
    }
    found = [f for f in demo.fns.values() if f.fn in private]
    assert len(found) == 8
    assert all(f.api_visibility == "private" for f in found)


def test_refused_duplicate_work_call_keeps_the_running_job_slot(real_claim, monkeypatch):
    def fake(*args, **kwargs):
        yield "int a;\n"
        yield "int b;\n"

    monkeypatch.setattr(app, "stream_conversion", fake)
    request = visitor_request(session="c3")
    start_convert("gpt-x", "x", "", "", request)
    running = convert("groq", "gpt-x", "console.log(1)", "c++20", 0.2, "", request)
    next(running)
    next(running)
    with pytest.raises(gr.Error, match=re.escape(limits.NOT_STARTED)):
        list(convert("groq", "gpt-x", "console.log(1)", "c++20", 0.2, "", request))
    assert "c3" in limits.SLOTS["convert"].jobs
    running.close()
    assert "c3" not in limits.SLOTS["convert"].jobs


def test_on_page_closed_frees_the_pages_waiting_jobs():
    start_convert("gpt-x", "x", "", "", visitor_request(session="gone"))
    app.on_page_closed(visitor_request(session="gone"))
    assert "gone" not in limits.SLOTS["convert"].jobs
    app.on_page_closed(None)


def test_wiring_unload_frees_waiting_jobs(wired):
    demo, _, _ = wired
    assert any(f.fn is app.on_page_closed for f in demo.fns.values())


def run_only_blocks(blocks):
    stdin = next(b for b in blocks if getattr(b, "label", None) == "stdin for both programs")
    verdict = next(b for b in blocks if has_class(b, "j2c-verdict-area"))
    outputs = next(b for b in blocks if has_class(b, "j2c-outputs"))
    return [stdin, verdict, outputs]


@pytest.mark.parametrize(
    ("allowed", "problem", "shown"),
    [(False, None, False), (True, "Docker is not running.", False), (True, None, True)],
)
def test_build_ui_run_only_blocks_follow_run_button(monkeypatch, allowed, problem, shown):
    monkeypatch.setattr(app, "list_models", lambda _: pytest.fail("list_models called"))
    monkeypatch.setattr(runner, "execution_allowed", lambda: allowed)
    monkeypatch.setattr(runner, "sandbox_problem", lambda: problem)
    blocks = list(walk(app.build_ui()))
    assert [b.visible for b in run_only_blocks(blocks)] == [shown, shown, shown]


def test_convert_only_texts():
    assert app.SUBTITLE == (
        "Pick a free model, convert, then run both programs to check they agree."
    )
    assert app.SUBTITLE_CONVERT_ONLY == "Pick a free model and convert JavaScript to modern C++."
    assert app.DONE_CONVERT_ONLY.format(model="gpt-x") == "Done with `gpt-x`."


@pytest.mark.parametrize(("allowed", "problem"), [(False, None), (True, "Docker is not running.")])
def test_convert_done_omits_run_hint_when_runs_unavailable(
    fake_stream, monkeypatch, allowed, problem
):
    monkeypatch.setattr(runner, "execution_allowed", lambda: allowed)
    monkeypatch.setattr(runner, "sandbox_problem", lambda: problem)
    fake_stream(CPP_PIECES)
    assert list(run_convert())[-1][1] == app.DONE_CONVERT_ONLY.format(model="gpt-x")


@pytest.mark.parametrize(
    ("allowed", "problem", "subtitle"),
    [
        (False, None, "SUBTITLE_CONVERT_ONLY"),
        (True, "No Docker.", "SUBTITLE_CONVERT_ONLY"),
        (True, None, "SUBTITLE"),
    ],
)
def test_build_ui_subtitle_matches_run_availability(monkeypatch, allowed, problem, subtitle):
    monkeypatch.setattr(app, "list_models", lambda _: pytest.fail("list_models called"))
    monkeypatch.setattr(runner, "execution_allowed", lambda: allowed)
    monkeypatch.setattr(runner, "sandbox_problem", lambda: problem)
    texts = [b.value for b in walk(app.build_ui()) if isinstance(b, gr.Markdown)]
    assert f"# JavaScript → C++\n{getattr(app, subtitle)}" in texts


def test_build_ui_public_mode_offers_only_configured_providers(monkeypatch):
    monkeypatch.setattr(app, "list_models", lambda _: pytest.fail("list_models called"))
    for name in ("OPENROUTER_API_KEY", "GEMINI_API_KEY", "OLLAMA_BASE_URL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GROQ_API_KEY", "x")
    monkeypatch.setenv("HOST", "0.0.0.0")
    dropdown = next(
        b for b in walk(app.build_ui()) if isinstance(b, gr.Dropdown) and b.label == "Provider"
    )
    assert [value for _, value in dropdown.choices] == ["groq"]
    assert dropdown.value == "groq"


def test_load_models_public_mode_hides_provider_details(monkeypatch):
    monkeypatch.setenv("HOST", "0.0.0.0")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://10.0.0.5:11434/v1")
    detail = "Couldn't list models (Connection refused for url 'http://10.0.0.5:11434/v1/models')."
    monkeypatch.setattr(app, "list_models", lambda _: ([], detail))
    status = app.load_models("ollama", "", "")[0]
    assert "10.0.0.5" not in status
    assert status == f"**{app.get_provider('ollama').label}** ready.\n\n_{app.MODELS_UNAVAILABLE}_"
    assert (
        app.MODELS_UNAVAILABLE
        == "Couldn't list models right now. Try another provider or reload later."
    )


@pytest.mark.parametrize("runs", [True, False])
def test_main_summary_names_runs_only_when_runs_possible(monkeypatch, capsys, runs):
    monkeypatch.setenv("HOST", "0.0.0.0")
    monkeypatch.setattr(app, "can_run", lambda: runs)
    monkeypatch.setattr(app, "build_ui", lambda: NS(queue=lambda: NS(launch=lambda **kw: None)))
    app.main()
    assert limits.startup_summary(runs=runs) in capsys.readouterr().out


def test_visitor_comes_from_configured_header(monkeypatch, capsys):
    monkeypatch.setenv("JS2CPP_CLIENT_IP_HEADER", "CF-Connecting-IP")
    request = NS(client=NS(host="172.71.1.1"), headers={"cf-connecting-ip": "81.40.1.2"})
    assert app._visitor(request) == "81.40.1.2"
    assert app._visitor(NS(client=NS(host="172.71.1.1"), headers={})) == "172.71.1.1"
    assert limits.HEADER_MISSING.format(name="CF-Connecting-IP") in capsys.readouterr().out


def test_same_visitor_through_different_proxies_is_one_visitor(monkeypatch, real_claim):
    monkeypatch.setenv("JS2CPP_CLIENT_IP_HEADER", "CF-Connecting-IP")
    monkeypatch.setenv("HOST", "0.0.0.0")
    ip = {"cf-connecting-ip": "81.40.1.2"}
    first = NS(client=NS(host="172.71.1.1"), headers=ip, session_hash="s1")
    second = NS(client=NS(host="172.71.9.9"), headers=ip, session_hash="s2")
    app._admit("convert", {}, first)
    assert limits.claim("convert", "s1", time.time())
    with pytest.raises(gr.Error, match="already have a conversion in progress"):
        app._admit("convert", {}, second)


def test_load_models_selects_provider_default(monkeypatch):
    models = ["antigravity-preview-05-2026", "gemini-3.5-flash", "gemini-3.8-flash"]
    monkeypatch.setattr(app, "list_models", lambda _: (models, None))
    _, _, controls = unpack_models_result(load_models("gemini", "x", "x"))
    assert controls[4]["value"] == "gemini-3.8-flash"
    assert controls[4]["choices"] == models


class BusyError(Exception):
    status_code = 503


def test_convert_maps_provider_503_to_busy_message(fake_stream):
    fake_stream(CPP_PIECES[:1], BusyError("Error code: 503 - high demand"))
    with pytest.raises(gr.Error, match=re.escape(limits.busy_message("gpt-x"))):
        list(run_convert())
