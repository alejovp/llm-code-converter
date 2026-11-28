"""Gradio UI. Run with `uv run js2cpp`."""

from __future__ import annotations

import html
import os
import time
from dataclasses import dataclass
from functools import partial

import gradio as gr
from dotenv import find_dotenv, load_dotenv

load_dotenv(find_dotenv(usecwd=True))

# Imported after load_dotenv so env-based defaults (e.g. OLLAMA_BASE_URL) apply.
from . import limits, runner  # noqa: E402
from .converter import CPP_STANDARDS, extract_code, stream_conversion  # noqa: E402
from .examples import EXAMPLES  # noqa: E402
from .providers import (  # noqa: E402
    DEFAULT_PROVIDER,
    default_model,
    get_provider,
    list_models,
    offered_providers,
)

BUSY_STATES = ("none", "loading", "converting", "running")


def is_blank(text: str | None) -> bool:
    return text is None or text.strip() == ""


@dataclass(frozen=True)
class ControlStates:
    convert: bool
    stop: bool
    run: bool
    run_label: str
    selectors: bool
    examples: bool


def control_states(
    model: str | None, js_code: str | None, cpp_code: str | None, busy: str | None
) -> ControlStates:
    busy = busy or "none"
    idle = busy == "none"
    return ControlStates(
        convert=not is_blank(model) and not is_blank(js_code) and idle,
        stop=busy == "converting",
        run=not is_blank(cpp_code) and idle,
        run_label="Running…" if busy == "running" else "Compile & run",
        selectors=idle,
        examples=idle,
    )


def control_updates(states: ControlStates) -> list:
    return [
        gr.update(interactive=states.convert),
        gr.update(interactive=states.stop),
        gr.update(interactive=states.run, value=states.run_label),
        gr.update(interactive=states.selectors),
        gr.update(interactive=states.selectors),
    ]


@dataclass(frozen=True)
class Verdict:
    outcome: str
    headline: str
    detail: str


JS_NOT_RUN = "Couldn't run the JavaScript to compare"


def build_verdict(
    comp: runner.RunResult,
    cpp_res: runner.RunResult | None,
    js_res: runner.RunResult | None,
) -> Verdict:
    setup = next((r for r in (comp, cpp_res, js_res) if r is not None and r.stage == "setup"), None)
    if setup is not None:
        return Verdict("warn", "Sandbox unavailable", setup.stderr)
    if cpp_res is None:
        return Verdict(
            "differ",
            "C++ didn't compile",
            "See the compiler output. Paste the error into Extra instructions and convert "
            "again, or try another model.",
        )
    if js_res is None:
        return Verdict("warn", JS_NOT_RUN, "The JavaScript editor is empty.")
    if not js_res.ok:
        stderr = js_res.stderr.strip()
        detail = "\n".join(stderr.splitlines()[:5]) if stderr else js_res.summary()
        return Verdict("warn", JS_NOT_RUN, detail)
    if not cpp_res.ok:
        return Verdict("differ", "C++ compiled but crashed or failed", "See the C++ output.")
    if runner.outputs_match(js_res.stdout, cpp_res.stdout):
        return Verdict(
            "agree",
            "Outputs match",
            f"JS {js_res.seconds:.3f}s, C++ {cpp_res.seconds:.3f}s, compile {comp.seconds:.1f}s",
        )
    return Verdict("differ", "Outputs differ", "Compare the two output panels below.")


def error_verdict(message: str) -> Verdict:
    return Verdict("warn", "Compile & run failed", message)


def verdict_html(verdict: Verdict | None) -> str:
    if verdict is None:
        return ""
    outcome = verdict.outcome
    return (
        f'<div class="j2c-verdict j2c-verdict-{outcome}" data-outcome="{outcome}">'
        f'<p class="j2c-verdict-headline">{html.escape(verdict.headline)}</p>'
        f'<p class="j2c-verdict-detail">{html.escape(verdict.detail)}</p></div>'
    )


TOKENS: dict[str, tuple[str, str]] = {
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

SANS_FONTS = [
    "system-ui",
    "-apple-system",
    "Segoe UI",
    "Roboto",
    "Helvetica Neue",
    "Arial",
    "sans-serif",
]
MONO_FONTS = ["ui-monospace", "SFMono-Regular", "Menlo", "Consolas", "monospace"]

TITLE_SIZE = "22px"
BODY_SIZE = "14px"
CODE_SIZE = "13px"
EDITOR_LINES = 22
CODE_LINE_HEIGHT = "1.4"
EDITOR_HEIGHT = f"calc({EDITOR_LINES} * {CODE_LINE_HEIGHT} * {CODE_SIZE} + 10px)"

LAYOUT_CSS = """
.gradio-container { width: 100% !important; max-width: 1200px !important; margin: 0 auto !important; }
.j2c-header > *, .j2c-editors > *, .j2c-outputs > *, .j2c-actions > * { min-width: 0 !important; }
.j2c-editors .j2c-js, .j2c-editors .j2c-cpp, .j2c-outputs .j2c-js, .j2c-outputs .j2c-cpp { contain: inline-size; }
.j2c-title h1 { font-size: TITLE; font-weight: 700; margin: 0; }
.j2c-title p { font-size: BODY; margin: 0; }
.j2c-editors .cm-editor, .j2c-editors .cm-content, .j2c-outputs textarea { font-size: CODE; }
.j2c-editors .cm-scroller { line-height: LINE_HEIGHT; height: EDITOR_HEIGHT !important; min-height: EDITOR_HEIGHT !important; max-height: EDITOR_HEIGHT !important; }
.j2c-js { border-left: 3px solid var(--j2c-js) !important; }
.j2c-cpp { border-left: 3px solid var(--j2c-cpp) !important; }
.j2c-examples > * { flex: 0 0 auto !important; width: auto !important; }
.j2c-verdict-area:not(:has(.j2c-verdict)) { display: none !important; }
.j2c-verdict { border-left: 3px solid; border-radius: 4px; padding: 8px 12px; }
.j2c-verdict p { margin: 0; font-size: BODY; }
.j2c-verdict-headline { font-weight: 700; }
.j2c-verdict-detail { color: var(--j2c-ink); white-space: pre-wrap; overflow-wrap: anywhere; }
.j2c-verdict-agree { background: var(--j2c-agree-tint); border-left-color: var(--j2c-agree); }
.j2c-verdict-agree .j2c-verdict-headline { color: var(--j2c-agree); }
.j2c-verdict-differ { background: var(--j2c-differ-tint); border-left-color: var(--j2c-differ); }
.j2c-verdict-differ .j2c-verdict-headline { color: var(--j2c-differ); }
.j2c-verdict-warn { background: var(--j2c-warn-tint); border-left-color: var(--j2c-warn); }
.j2c-verdict-warn .j2c-verdict-headline { color: var(--j2c-warn-text); }
@media (min-width: 480px) {
  .j2c-header, .j2c-editors, .j2c-outputs, .j2c-actions { flex-wrap: nowrap !important; }
  .j2c-actions > button { flex: 0 0 auto !important; width: auto !important; }
  .j2c-actions > .j2c-run { margin-left: auto !important; }
}
@media (max-width: 479px) {
  .j2c-header, .j2c-editors, .j2c-outputs { flex-direction: column !important; }
  .j2c-header > *, .j2c-editors > *, .j2c-outputs > * { width: 100% !important; }
  .j2c-actions { flex-wrap: nowrap !important; }
  .j2c-actions > button { flex: 1 1 0 !important; }
}
"""


def build_css(tokens: dict[str, tuple[str, str]]) -> str:
    light = " ".join(f"--j2c-{name}: {value[0]};" for name, value in tokens.items())
    dark = " ".join(f"--j2c-{name}: {value[1]};" for name, value in tokens.items())
    layout = (
        LAYOUT_CSS.replace("EDITOR_HEIGHT", EDITOR_HEIGHT)
        .replace("LINE_HEIGHT", CODE_LINE_HEIGHT)
        .replace("TITLE", TITLE_SIZE)
        .replace("BODY", BODY_SIZE)
        .replace("CODE", CODE_SIZE)
    )
    return f":root {{ {light} }}\n.dark {{ {dark} }}\n{layout}"


def build_theme() -> gr.themes.Base:
    body = gr.themes.Size(
        xxs=BODY_SIZE,
        xs=BODY_SIZE,
        sm=BODY_SIZE,
        md=BODY_SIZE,
        lg=BODY_SIZE,
        xl=BODY_SIZE,
        xxl=BODY_SIZE,
    )
    theme = gr.themes.Base(
        primary_hue="blue",
        secondary_hue="slate",
        neutral_hue="slate",
        text_size=body,
        font=SANS_FONTS,
        font_mono=MONO_FONTS,
    )
    light = {name: value[0] for name, value in TOKENS.items()}
    dark = {name: value[1] for name, value in TOKENS.items()}
    return theme.set(
        body_background_fill=light["paper"],
        body_background_fill_dark=dark["paper"],
        body_text_color=light["ink"],
        body_text_color_dark=dark["ink"],
        border_color_primary=light["line"],
        border_color_primary_dark=dark["line"],
        button_primary_background_fill=light["cpp"],
        button_primary_background_fill_dark=dark["cpp"],
        button_primary_background_fill_hover=light["cpp"],
        button_primary_background_fill_hover_dark=dark["cpp"],
        button_primary_text_color=light["convert-text"],
        button_primary_text_color_dark=dark["convert-text"],
        button_primary_border_color=light["cpp"],
        button_primary_border_color_dark=dark["cpp"],
    )


def launch_options() -> dict:
    return {
        "server_name": os.getenv("HOST", "127.0.0.1"),
        "server_port": int(os.getenv("PORT", "7860")),
        "css": build_css(TOKENS),
        "theme": build_theme(),
    }


LOADING = "Loading models…"
CONVERTING = "Converting…"
DONE = "Done with `{model}`. Hit Compile & run to verify it."
DONE_CONVERT_ONLY = "Done with `{model}`."
SUBTITLE = "Pick a free model, convert, then run both programs to check they agree."
SUBTITLE_CONVERT_ONLY = "Pick a free model and convert JavaScript to modern C++."
NO_CODE = "The model returned no code. Try another model."
STOPPED = "Conversion stopped."
FAILED = "Conversion failed."
MODELS_UNAVAILABLE = "Couldn't list models right now. Try another provider or reload later."


def can_run() -> bool:
    return runner.execution_allowed() and runner.sandbox_problem() is None


def models_status(status_text: str, models: list[str], warning: str | None) -> str:
    if warning:
        return f"{status_text}\n\n_{warning}_"
    return f"{status_text} {len(models)} models available."


def example_code(name: str, busy: str | None) -> str | None:
    return EXAMPLES[name] if (busy or "none") == "none" else None


def example_update(name: str, busy: str | None):
    code = example_code(name, busy)
    return gr.skip() if code is None else code


def _models_result(
    status: str,
    busy: str,
    models: list[str],
    js_code: str | None,
    cpp_code: str | None,
    selected: str | None = None,
) -> list:
    first = selected if selected in models else (models[0] if models else None)
    updates = control_updates(control_states(first, js_code, cpp_code, busy))
    updates[4] = gr.update(choices=models, value=first, **_strip_type(updates[4]))
    return [status, busy, *updates]


def _strip_type(update: dict) -> dict:
    return {key: value for key, value in update.items() if key != "__type__"}


def start_loading(js_code: str | None, cpp_code: str | None) -> list:
    return _models_result(LOADING, "loading", [], js_code, cpp_code)


def load_models(provider_id: str, js_code: str | None, cpp_code: str | None) -> list:
    models, warning = list_models(provider_id)
    public = limits.public_mode()
    if public and warning:
        print(f"{provider_id}: {warning}", flush=True)
        warning = MODELS_UNAVAILABLE
    status = models_status(get_provider(provider_id).status_text(public), models, warning)
    return _models_result(
        status, "none", models, js_code, cpp_code, default_model(provider_id, models)
    )


def _provider_choices() -> list[tuple[str, str]]:
    return [(p.label, p.id) for p in offered_providers(limits.public_mode())]


def _controls(
    model: str | None,
    js_code: str | None,
    cpp_code: str | None,
    busy: str,
    stop_requested: bool = False,
) -> list:
    updates = control_updates(control_states(model, js_code, cpp_code, busy))
    if stop_requested:
        updates[1] = gr.update(interactive=False)
    return updates


def _visitor(request: gr.Request | None) -> str:
    client = getattr(request, "client", None)
    visitor, warning = limits.visitor_address(
        getattr(request, "headers", None), getattr(client, "host", None)
    )
    if warning:
        print(warning, flush=True)
    return visitor


def _session(request: gr.Request | None) -> str:
    return getattr(request, "session_hash", None) or "local"


def _admit(action: str, fields: dict[str, str | None], request: gr.Request | None) -> None:
    message = limits.size_problem(fields) or limits.admit(
        action, _visitor(request), _session(request), time.time()
    )
    if message:
        raise gr.Error(message)


def _claim(action: str, fields: dict[str, str | None], request: gr.Request | None) -> None:
    message = limits.size_problem(fields)
    if not message and not limits.claim(action, _session(request), time.time()):
        message = limits.NOT_STARTED
    if message:
        raise gr.Error(message)


def start_convert(
    model: str | None,
    js_code: str | None,
    cpp_code: str | None,
    extra: str | None = None,
    request: gr.Request = None,
) -> list:
    _admit("convert", {"JavaScript": js_code, "Extra instructions": extra}, request)
    return [
        "",
        CONVERTING,
        "converting",
        False,
        *_controls(model, js_code, cpp_code, "converting"),
    ]


def convert(provider_id, model, js_code, std, temperature, extra, request: gr.Request = None):
    js_code, extra = js_code or "", extra or ""
    streaming = [gr.skip() for _ in range(2 + len(_controls(model, js_code, "", "none")))]
    cpp = shown = ""
    info: dict = {}
    claimed = False
    try:
        _claim("convert", {"JavaScript": js_code, "Extra instructions": extra}, request)
        claimed = True
        if not model:
            raise ValueError("No model selected.")
        yield [cpp, *streaming]
        for reply in stream_conversion(
            provider_id,
            model,
            js_code,
            std=std,
            temperature=temperature,
            extra_instructions=extra,
            max_tokens=limits.MAX_REPLY_TOKENS,
            info=info,
        ):
            cpp = extract_code(reply)
            if is_blank(cpp) and not is_blank(shown):
                yield [gr.skip(), *streaming]
                continue
            shown = cpp
            yield [cpp, *streaming]
    except Exception as exc:
        yield [shown, FAILED, "none", *_controls(model, js_code, shown, "none")]
        if isinstance(exc, gr.Error):
            raise
        if limits.is_quota_error(exc):
            message = limits.quota_message(get_provider(provider_id).label)
        elif limits.is_busy_error(exc):
            message = limits.busy_message(model)
        else:
            message = str(exc)
        raise gr.Error(message) from exc
    finally:
        if claimed:
            limits.finish("convert", _session(request))
    done = DONE if can_run() else DONE_CONVERT_ONLY
    status = done.format(model=model) if cpp.strip() else NO_CODE
    if info.get("finish_reason") == "length":
        status += f"\n\n_{limits.REPLY_CUT}_"
    yield [cpp, status, "none", *_controls(model, js_code, cpp, "none")]


def stop_convert() -> list:
    return [True, gr.update(interactive=False)]


def finish_convert(
    model: str | None,
    js_code: str | None,
    cpp_code: str | None,
    stop_requested: bool | None,
    request: gr.Request = None,
) -> list:
    limits.finish("convert", _session(request))
    status = STOPPED if stop_requested else gr.skip()
    return [status, False, "none", *_controls(model, js_code, cpp_code, "none")]


def finish(
    model: str | None, js_code: str | None, cpp_code: str | None, request: gr.Request = None
) -> list:
    limits.finish("run", _session(request))
    return ["none", *_controls(model, js_code, cpp_code, "none")]


def on_page_closed(request: gr.Request = None) -> None:
    limits.page_closed(_session(request))


def _fmt(label: str, res: runner.RunResult | None) -> str:
    if res is None:
        return ""
    parts = [f"[{label}: {res.summary()}]"]
    if res.stdout:
        parts.append(res.stdout.rstrip())
    if res.stderr:
        parts.append(f"--- stderr ---\n{res.stderr.rstrip()}")
    return "\n".join(parts)


def start_run(
    model: str | None,
    js_code: str | None,
    cpp_code: str | None,
    stdin: str | None = None,
    request: gr.Request = None,
) -> list:
    _admit("run", {"JavaScript": js_code, "C++": cpp_code, "stdin": stdin}, request)
    return ["", "", "", "running", *_controls(model, js_code, cpp_code, "running")]


def compile_and_run(js_code, cpp_code, std, stdin, request: gr.Request = None):
    js_code, cpp_code, stdin = js_code or "", cpp_code or "", stdin or ""
    if not runner.execution_allowed():
        raise gr.Error("Execution is disabled (JS2CPP_ALLOW_EXEC=0).")
    if not cpp_code.strip():
        raise gr.Error("Convert something first.")
    _claim("run", {"JavaScript": js_code, "C++": cpp_code, "stdin": stdin}, request)
    try:
        return _compile_and_run(js_code, cpp_code, std, stdin)
    finally:
        limits.finish("run", _session(request))


def _compile_and_run(js_code: str, cpp_code: str, std: str, stdin: str) -> list:
    try:
        js_res = runner.run_js(js_code, stdin) if js_code.strip() else None
        comp, cpp_res = runner.run_cpp(cpp_code, stdin, std=std)

        cpp_out = (
            _fmt("compile", comp)
            if cpp_res is None
            else (
                (_fmt("compile warnings", comp) + "\n\n" if comp.stderr else "")
                + _fmt("C++", cpp_res)
            )
        )
        js_out = _fmt("JavaScript", js_res)
        verdict = build_verdict(comp, cpp_res, js_res)
    except Exception as exc:
        return [verdict_html(error_verdict(str(exc))), "", ""]
    return [verdict_html(verdict), js_out, cpp_out]


def on_cpp_input(
    model: str | None,
    js_code: str | None,
    cpp_code: str | None,
    busy: str | None,
    stop_requested: bool | None = False,
) -> list:
    return ["", *refresh_controls(model, js_code, cpp_code, busy, stop_requested)]


def refresh_controls(
    model: str | None,
    js_code: str | None,
    cpp_code: str | None,
    busy: str | None,
    stop_requested: bool | None = False,
) -> list:
    return _controls(model, js_code, cpp_code, busy or "none", bool(stop_requested))


def build_ui() -> gr.Blocks:
    offered = [provider_id for _, provider_id in _provider_choices()]
    first_id = DEFAULT_PROVIDER if DEFAULT_PROVIDER in offered else offered[0]
    first_example = next(iter(EXAMPLES.values()))
    runs = can_run()

    with gr.Blocks(title="JS → C++ converter") as demo:
        with gr.Row(elem_classes=["j2c-header"], equal_height=True):
            with gr.Column(elem_classes=["j2c-title"], scale=3, min_width=0):
                gr.Markdown(f"# JavaScript → C++\n{SUBTITLE if runs else SUBTITLE_CONVERT_ONLY}")
            provider = gr.Dropdown(
                _provider_choices(),
                value=first_id,
                label="Provider",
                interactive=False,
                scale=2,
                min_width=0,
            )
            model = gr.Dropdown(
                [], value=None, label="Model", interactive=False, scale=3, min_width=0
            )
        status = gr.Markdown(LOADING)

        with gr.Row(elem_classes=["j2c-editors"]):
            with gr.Column(min_width=0):
                js_code = gr.Code(
                    first_example,
                    language="javascript",
                    label="JavaScript",
                    interactive=True,
                    lines=EDITOR_LINES,
                    max_lines=EDITOR_LINES,
                    elem_classes=["j2c-js"],
                )
            with gr.Column(min_width=0):
                cpp_code = gr.Code(
                    "",
                    language="cpp",
                    label="C++",
                    interactive=True,
                    lines=EDITOR_LINES,
                    max_lines=EDITOR_LINES,
                    elem_classes=["j2c-cpp"],
                )

        with gr.Row(elem_classes=["j2c-examples"]):
            gr.Markdown("Examples", scale=0, min_width=0)
            example_btns = {
                name: gr.Button(name, size="sm", variant="secondary", scale=0, min_width=0)
                for name in EXAMPLES
            }

        with gr.Accordion("Options", open=False):
            with gr.Row():
                std = gr.Dropdown(list(CPP_STANDARDS), value="c++20", label="C++ standard")
                temperature = gr.Slider(0, 1, value=0.2, step=0.05, label="Temperature")
            extra = gr.Textbox(
                label="Extra instructions",
                lines=3,
                placeholder="e.g. use int64_t for integers, avoid exceptions, or paste a compiler error to fix",
            )
            stdin = gr.Textbox(label="stdin for both programs", lines=2, visible=runs)

        with gr.Row(elem_classes=["j2c-actions"]):
            convert_btn = gr.Button(
                "Convert", variant="primary", interactive=False, scale=0, min_width=0
            )
            stop_btn = gr.Button(
                "Stop", variant="secondary", interactive=False, scale=0, min_width=0
            )
            run_btn = gr.Button(
                "Compile & run",
                variant="secondary",
                interactive=False,
                visible=runs,
                scale=0,
                min_width=0,
                elem_classes=["j2c-run"],
            )

        verdict = gr.HTML(
            "", elem_classes=["j2c-verdict-area"], container=False, padding=False, visible=runs
        )

        with gr.Row(elem_classes=["j2c-outputs"], visible=runs):
            with gr.Column(min_width=0):
                js_out = gr.Textbox(
                    label="JavaScript output", lines=12, max_lines=12, elem_classes=["j2c-js"]
                )
            with gr.Column(min_width=0):
                cpp_out = gr.Textbox(
                    label="C++ output", lines=12, max_lines=12, elem_classes=["j2c-cpp"]
                )

        busy = gr.State("loading")
        stop_requested = gr.State(False)
        controls = [convert_btn, stop_btn, run_btn, provider, model]
        live = [model, js_code, cpp_code]

        demo.load(load_models, [provider, js_code, cpp_code], [status, busy, *controls])
        provider.change(
            start_loading, [js_code, cpp_code], [status, busy, *controls], queue=False
        ).then(load_models, [provider, js_code, cpp_code], [status, busy, *controls])

        conv_event = convert_btn.click(
            start_convert,
            [*live, extra],
            [verdict, status, busy, stop_requested, *controls],
            concurrency_limit=None,
            api_visibility="private",
            trigger_mode="once",
        ).success(
            convert,
            [provider, model, js_code, std, temperature, extra],
            [cpp_code, status, busy, *controls],
            concurrency_limit=limits.RUNNING["convert"],
            concurrency_id="convert",
            api_visibility="private",
        )
        finished = [status, stop_requested, busy, *controls]
        conv_event.then(finish_convert, [*live, stop_requested], finished, api_visibility="private")
        conv_event.failure(
            finish_convert, [*live, stop_requested], finished, api_visibility="private"
        )
        stop_btn.click(
            stop_convert, None, [stop_requested, stop_btn], queue=False, cancels=[conv_event]
        )

        run_event = run_btn.click(
            start_run,
            [*live, stdin],
            [verdict, js_out, cpp_out, busy, *controls],
            concurrency_limit=None,
            api_visibility="private",
            trigger_mode="once",
        ).success(
            compile_and_run,
            [js_code, cpp_code, std, stdin],
            [verdict, js_out, cpp_out],
            concurrency_limit=limits.RUNNING["run"],
            concurrency_id="run",
            api_visibility="private",
        )
        run_event.then(finish, live, [busy, *controls], api_visibility="private")
        run_event.failure(finish, live, [busy, *controls], api_visibility="private")

        cpp_code.input(on_cpp_input, [*live, busy, stop_requested], [verdict, *controls])
        js_code.change(refresh_controls, [*live, busy, stop_requested], controls)
        model.change(refresh_controls, [*live, busy, stop_requested], controls)

        for name, btn in example_btns.items():
            btn.click(partial(example_update, name), busy, js_code, queue=False)

        demo.unload(on_page_closed)

    return demo


def main() -> None:
    if runner.execution_allowed() and (problem := runner.sandbox_problem()):
        print(f"Compile & run is disabled: {problem}")
    if limits.public_mode():
        print(limits.startup_summary(runs=can_run()))
    build_ui().queue().launch(**launch_options())


if __name__ == "__main__":
    main()
