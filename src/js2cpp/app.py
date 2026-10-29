"""Gradio UI. Run with `uv run js2cpp`."""

from __future__ import annotations

import os

import gradio as gr
from dotenv import find_dotenv, load_dotenv

load_dotenv(find_dotenv(usecwd=True))

# Imported after load_dotenv so env-based defaults (e.g. OLLAMA_BASE_URL) apply.
from . import runner  # noqa: E402
from .converter import CPP_STANDARDS, extract_code, stream_conversion  # noqa: E402
from .examples import EXAMPLES  # noqa: E402
from .providers import DEFAULT_PROVIDER, PROVIDERS, get_provider, list_models  # noqa: E402


def _provider_choices() -> list[tuple[str, str]]:
    return [(p.label, p.id) for p in PROVIDERS.values()]


def on_provider_change(provider_id: str):
    models, warning = list_models(provider_id)
    status = get_provider(provider_id).status_text()
    if warning:
        status += f"\n\n_{warning}_"
    else:
        status += f" {len(models)} models available."
    return gr.Dropdown(choices=models, value=models[0] if models else None), status


def convert(provider_id, model, js_code, std, temperature, extra):
    """Stream the conversion into the C++ editor."""
    js_code, extra = js_code or "", extra or ""
    if not model:
        raise gr.Error("No model selected.")
    try:
        yield "", "Converting..."
        cpp = ""
        for reply in stream_conversion(
            provider_id, model, js_code, std=std, temperature=temperature, extra_instructions=extra
        ):
            cpp = extract_code(reply)
            yield cpp, "Converting..."
        if not cpp.strip():
            yield cpp, "The model returned no code. Try another model."
        else:
            yield cpp, f"Done with `{model}`. Hit **Compile & run** to verify it."
    except Exception as exc:  # surface provider errors (rate limits, bad key) in the UI
        raise gr.Error(str(exc)) from exc


def _fmt(label: str, res: runner.RunResult | None) -> str:
    if res is None:
        return ""
    parts = [f"[{label}: {res.summary()}]"]
    if res.stdout:
        parts.append(res.stdout.rstrip())
    if res.stderr:
        parts.append(f"--- stderr ---\n{res.stderr.rstrip()}")
    return "\n".join(parts)


def compile_and_run(js_code, cpp_code, std, stdin):
    js_code, cpp_code, stdin = js_code or "", cpp_code or "", stdin or ""
    if not runner.execution_allowed():
        raise gr.Error("Execution is disabled (JS2CPP_ALLOW_EXEC=0).")
    if not cpp_code.strip():
        raise gr.Error("Convert something first.")

    js_res = runner.run_js(js_code, stdin) if js_code.strip() else None
    comp, cpp_res = runner.run_cpp(cpp_code, stdin, std=std)

    cpp_out = (
        _fmt("compile", comp)
        if cpp_res is None
        else (
            (_fmt("compile warnings", comp) + "\n\n" if comp.stderr else "") + _fmt("C++", cpp_res)
        )
    )
    js_out = _fmt("JavaScript", js_res)

    if cpp_res is None:
        verdict = "### ❌ C++ didn't compile\nSee the compiler output. Paste the error into *Extra instructions* and convert again, or try another model."
    elif js_res is None or not js_res.ok:
        verdict = "### ⚠️ Couldn't run the JavaScript to compare\n" + (
            js_res.stderr if js_res else ""
        )
    elif not cpp_res.ok:
        verdict = "### ❌ C++ compiled but crashed or failed"
    elif runner.outputs_match(js_res.stdout, cpp_res.stdout):
        verdict = (
            f"### ✅ Outputs match\nJS {js_res.seconds:.3f}s · C++ {cpp_res.seconds:.3f}s "
            f"(compile {comp.seconds:.1f}s)"
        )
    else:
        verdict = "### ❌ Outputs differ\nCompare the two panels below."
    return verdict, js_out, cpp_out


def build_ui() -> gr.Blocks:
    first_id = DEFAULT_PROVIDER if DEFAULT_PROVIDER in PROVIDERS else next(iter(PROVIDERS))
    first_example = next(iter(EXAMPLES.values()))

    with gr.Blocks(title="JS → C++ converter") as demo:
        gr.Markdown(
            "# JavaScript → C++ converter\nPick a free model, paste JavaScript, convert, then compile & run both to check they agree."
        )

        with gr.Row(equal_height=True):
            provider = gr.Dropdown(_provider_choices(), value=first_id, label="Provider", scale=2)
            model = gr.Dropdown([], label="Model", scale=4)
        status = gr.Markdown()

        with gr.Row():
            with gr.Column():
                js_code = gr.Code(
                    first_example,
                    language="javascript",
                    label="JavaScript",
                    interactive=True,
                    lines=22,
                )
            with gr.Column():
                cpp_code = gr.Code("", language="cpp", label="C++", interactive=True, lines=22)

        with gr.Accordion("Options", open=False):
            with gr.Row():
                std = gr.Dropdown(list(CPP_STANDARDS), value="c++20", label="C++ standard")
                temperature = gr.Slider(0, 1, value=0.2, step=0.05, label="Temperature")
            extra = gr.Textbox(
                label="Extra instructions",
                lines=3,
                placeholder="e.g. use int64_t for integers, avoid exceptions, or paste a compiler error to fix",
            )
            stdin = gr.Textbox(label="stdin for both programs", lines=2)

        with gr.Row():
            convert_btn = gr.Button("Convert", variant="primary")
            stop_btn = gr.Button("Stop", variant="stop")
            run_btn = gr.Button(
                "Compile & run", variant="secondary", visible=runner.execution_allowed()
            )

        verdict = gr.Markdown()
        with gr.Row():
            js_out = gr.Textbox(label="JavaScript output", lines=10, max_lines=30)
            cpp_out = gr.Textbox(label="C++ output", lines=10, max_lines=30)

        gr.Examples(
            [[c] for c in EXAMPLES.values()],
            inputs=[js_code],
            example_labels=list(EXAMPLES.keys()),
            label="Examples",
        )

        provider.change(on_provider_change, [provider], [model, status])
        demo.load(on_provider_change, [provider], [model, status])

        conv = convert_btn.click(
            convert, [provider, model, js_code, std, temperature, extra], [cpp_code, status]
        )
        stop_btn.click(None, cancels=[conv])
        run_btn.click(compile_and_run, [js_code, cpp_code, std, stdin], [verdict, js_out, cpp_out])

    return demo


def main() -> None:
    build_ui().queue().launch(
        server_name=os.getenv("HOST", "127.0.0.1"),
        server_port=int(os.getenv("PORT", "7860")),
    )


if __name__ == "__main__":
    main()
