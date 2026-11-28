from js2cpp.providers import (
    default_model,
    filter_chat_models,
    filter_openrouter,
    get_provider,
    offered_providers,
)


def test_openrouter_keeps_only_free_text_models():
    data = [
        {"id": "a/free-model:free", "pricing": {"prompt": "0", "completion": "0"}},
        {"id": "b/zero-priced", "pricing": {"prompt": "0", "completion": "0.0"}},
        {"id": "c/paid", "pricing": {"prompt": "0.000001", "completion": "0.000002"}},
        {"id": "d/img:free", "pricing": {}, "architecture": {"output_modalities": ["image"]}},
        {"id": "openrouter/auto", "pricing": {"prompt": "0", "completion": "0"}},
    ]
    assert filter_openrouter(data) == ["a/free-model:free", "b/zero-priced"]


def test_chat_filter_drops_non_chat_and_strips_prefix():
    data = [
        {"id": "models/gemini-2.5-flash"},
        {"id": "whisper-large-v3"},
        {"id": "meta-llama/llama-guard-4-12b"},
        {"id": "llama-3.3-70b-versatile"},
        {"id": "models/text-embedding-004"},
    ]
    assert filter_chat_models(data) == ["gemini-2.5-flash", "llama-3.3-70b-versatile"]


def test_key_detection(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    assert not get_provider("groq").is_configured
    monkeypatch.setenv("GROQ_API_KEY", "x")
    assert get_provider("groq").is_configured
    assert get_provider("ollama").is_configured  # local, no key


def test_missing_key_text_names_env_and_signup(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    provider = get_provider("groq")
    assert provider.status_text() == (
        f"**{provider.label}** needs `GROQ_API_KEY` (in `.env` or as an environment variable). "
        f"Get a free key at <{provider.signup_url}>."
    )


def test_every_status_text_ends_a_sentence(monkeypatch):
    for name in ("OPENROUTER_API_KEY", "GROQ_API_KEY", "GEMINI_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    for provider_id in ("openrouter", "groq", "gemini", "ollama"):
        assert get_provider(provider_id).status_text().endswith(".")


KEY_ENVS = ("OPENROUTER_API_KEY", "GROQ_API_KEY", "GEMINI_API_KEY", "OLLAMA_BASE_URL")


def offered_ids(public):
    return [p.id for p in offered_providers(public)]


def test_local_mode_offers_every_provider(monkeypatch):
    for name in KEY_ENVS:
        monkeypatch.delenv(name, raising=False)
    assert offered_ids(False) == ["openrouter", "groq", "gemini", "ollama"]


def test_public_mode_offers_only_configured_providers(monkeypatch):
    for name in KEY_ENVS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GROQ_API_KEY", "x")
    assert offered_ids(True) == ["groq"]
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://ollama:11434/v1")
    assert offered_ids(True) == ["groq", "ollama"]


def test_public_mode_without_any_configured_provider_offers_all(monkeypatch):
    for name in KEY_ENVS:
        monkeypatch.delenv(name, raising=False)
    assert offered_ids(True) == ["openrouter", "groq", "gemini", "ollama"]


def test_public_status_texts_never_show_urls_or_env_names(monkeypatch):
    for name in KEY_ENVS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GROQ_API_KEY", "x")
    groq, gemini, ollama = (get_provider(p) for p in ("groq", "gemini", "ollama"))
    assert groq.status_text(public=True) == f"**{groq.label}** ready."
    assert gemini.status_text(public=True) == f"**{gemini.label}** isn't available on this site."
    assert ollama.status_text(public=True) == f"**{ollama.label}** isn't available on this site."
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://10.0.0.5:11434/v1")
    assert ollama.status_text(public=True) == f"**{ollama.label}** ready."


def test_default_model_prefers_newest_plain_gemini_flash():
    models = [
        "antigravity-preview-05-2026",
        "gemini-2.5-flash",
        "gemini-3-flash-preview",
        "gemini-3.5-flash",
        "gemini-3.5-flash-lite",
        "gemini-3.8-flash",
        "gemini-3.10-pro",
    ]
    assert default_model("gemini", models) == "gemini-3.8-flash"


def test_default_model_falls_back_to_first():
    assert default_model("gemini", ["gemini-3.10-pro", "other"]) == "gemini-3.10-pro"
    assert default_model("groq", ["b-model", "a-model"]) == "b-model"
    assert default_model("gemini", []) is None


def test_default_provider_is_gemini_unless_configured(monkeypatch):
    import importlib

    import js2cpp.providers as providers

    monkeypatch.delenv("DEFAULT_PROVIDER", raising=False)
    assert importlib.reload(providers).DEFAULT_PROVIDER == "gemini"
    monkeypatch.setenv("DEFAULT_PROVIDER", "openrouter")
    assert importlib.reload(providers).DEFAULT_PROVIDER == "openrouter"
    monkeypatch.delenv("DEFAULT_PROVIDER")
    importlib.reload(providers)
