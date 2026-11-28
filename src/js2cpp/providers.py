"""Free LLM providers, all reached through OpenAI-compatible endpoints.

Every provider here has a free tier (or runs locally), so the whole app costs
nothing to use. Model lists are fetched live from each provider's `/models`
endpoint and filtered down to free / chat-capable models.
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable
from dataclasses import dataclass, field

ModelFilter = Callable[[list[dict]], list[str]]


# ---------------------------------------------------------------------------
# Model-list filters (pure functions, unit tested)
# ---------------------------------------------------------------------------


def _is_zero(value: object) -> bool:
    try:
        return float(value) == 0.0  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return False


def filter_openrouter(models: list[dict]) -> list[str]:
    """Keep only OpenRouter models that are free for both prompt and completion."""
    out = []
    for m in models:
        mid = m.get("id", "")
        pricing = m.get("pricing") or {}
        free = mid.endswith(":free") or (
            _is_zero(pricing.get("prompt")) and _is_zero(pricing.get("completion"))
        )
        modality = (m.get("architecture") or {}).get("output_modalities") or ["text"]
        if free and "text" in modality and mid != "openrouter/auto":
            out.append(mid)
    return sorted(set(out))


_NON_CHAT = (
    "whisper",
    "tts",
    "guard",
    "playai",
    "embed",
    "imagen",
    "image",
    "aqa",
    "live",
    "audio",
    "transcribe",
    "moderation",
    "orpheus",
)


def filter_chat_models(models: list[dict]) -> list[str]:
    """Drop speech / embedding / safety models; strip Gemini's `models/` prefix."""
    out = []
    for m in models:
        mid = (m.get("id") or "").removeprefix("models/")
        if mid and not any(tag in mid.lower() for tag in _NON_CHAT):
            out.append(mid)
    return sorted(set(out))


def filter_all(models: list[dict]) -> list[str]:
    return sorted({m["id"] for m in models if m.get("id")})


# ---------------------------------------------------------------------------
# Provider registry
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Provider:
    id: str
    label: str
    base_url: str
    api_key_env: str | None  # None => no key needed (local)
    signup_url: str
    model_filter: ModelFilter = filter_all
    extra_headers: dict[str, str] = field(default_factory=dict)
    base_url_env: str | None = None
    default_pattern: str | None = None

    @property
    def api_key(self) -> str | None:
        if self.api_key_env is None:
            return "not-needed"
        return os.getenv(self.api_key_env) or None

    @property
    def is_configured(self) -> bool:
        return self.api_key is not None

    @property
    def is_set_up(self) -> bool:
        if self.api_key_env is not None:
            return self.is_configured
        return bool(self.base_url_env and os.getenv(self.base_url_env))

    def status_text(self, public: bool = False) -> str:
        if public:
            if self.is_set_up:
                return f"**{self.label}** ready."
            return f"**{self.label}** isn't available on this site."
        if self.api_key_env is None:
            return f"**{self.label}** runs locally at `{self.base_url}` (no key needed)."
        if self.is_configured:
            return f"**{self.label}** ready (`{self.api_key_env}` found)."
        return (
            f"**{self.label}** needs `{self.api_key_env}` (in `.env` or as an environment variable). "
            f"Get a free key at <{self.signup_url}>."
        )


PROVIDERS: dict[str, Provider] = {
    p.id: p
    for p in (
        Provider(
            id="openrouter",
            label="OpenRouter (free models)",
            base_url="https://openrouter.ai/api/v1",
            api_key_env="OPENROUTER_API_KEY",
            signup_url="https://openrouter.ai/keys",
            model_filter=filter_openrouter,
            extra_headers={"HTTP-Referer": "http://localhost", "X-Title": "js2cpp"},
        ),
        Provider(
            id="groq",
            label="Groq (free tier)",
            base_url="https://api.groq.com/openai/v1",
            api_key_env="GROQ_API_KEY",
            signup_url="https://console.groq.com/keys",
            model_filter=filter_chat_models,
        ),
        Provider(
            id="gemini",
            label="Google Gemini (free tier)",
            base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
            api_key_env="GEMINI_API_KEY",
            signup_url="https://aistudio.google.com/apikey",
            model_filter=filter_chat_models,
            default_pattern=r"gemini-(\d+(?:\.\d+)*)-flash",
        ),
        Provider(
            id="ollama",
            label="Ollama (local)",
            base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1"),
            api_key_env=None,
            signup_url="https://ollama.com/download",
            base_url_env="OLLAMA_BASE_URL",
        ),
    )
}

DEFAULT_PROVIDER = os.getenv("DEFAULT_PROVIDER", "openrouter")


def offered_providers(public: bool) -> list[Provider]:
    providers = list(PROVIDERS.values())
    if not public:
        return providers
    return [p for p in providers if p.is_set_up] or providers


def default_model(provider_id: str, models: list[str]) -> str | None:
    pattern = get_provider(provider_id).default_pattern
    matches = []
    for name in models:
        found = re.fullmatch(pattern, name) if pattern else None
        if found:
            matches.append((tuple(int(part) for part in found.group(1).split(".")), name))
    if matches:
        return max(matches)[1]
    return models[0] if models else None


def get_provider(provider_id: str) -> Provider:
    try:
        return PROVIDERS[provider_id]
    except KeyError as exc:
        raise ValueError(f"Unknown provider: {provider_id!r}") from exc


# ---------------------------------------------------------------------------
# Live model listing
# ---------------------------------------------------------------------------


def list_models(provider_id: str) -> tuple[list[str], str | None]:
    """Return (models, warning). On any failure the list is empty and warning says why."""
    provider = get_provider(provider_id)
    import httpx  # imported lazily so pure helpers stay dependency-free

    headers = dict(provider.extra_headers)
    if provider.api_key and provider.api_key_env:
        headers["Authorization"] = f"Bearer {provider.api_key}"
    url = provider.base_url.rstrip("/") + "/models"
    try:
        resp = httpx.get(url, headers=headers, timeout=10)
        resp.raise_for_status()
        models = provider.model_filter(resp.json().get("data", []))
        if not models:
            raise ValueError("provider returned no usable models")
    except Exception as exc:  # noqa: BLE001
        return [], f"Couldn't list models ({exc})."
    return models, None
