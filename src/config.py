from __future__ import annotations

import json
import os
import shutil
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

PROJECT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_DIR / ".env", override=True)

VALID_EFFORTS: tuple[str, ...] = ("low", "medium", "high")
_EFFORT_SUFFIXES: tuple[str, ...] = ("-xhigh", "-high", "-medium", "-low")

VALID_PROVIDERS: tuple[str, ...] = (
    "agy",
    "codex",
    "claude",
    "gemini_api",
    "openai_api",
    "anthropic_api",
)
CLI_PROVIDERS: frozenset[str] = frozenset({"agy", "codex", "claude"})
API_PROVIDERS: frozenset[str] = frozenset({"gemini_api", "openai_api", "anthropic_api"})

DEFAULT_OPENAI_BASE_URL = "https://api.openai.com/v1"

PROVIDER_CATALOG: dict[str, dict[str, Any]] = {
    "agy": {
        "id": "agy",
        "label": "Antigravity CLI (agy)",
        "short_label": "agy",
        "kind": "cli",
        "description": "Usa o agy autenticado localmente e os créditos da sua conta.",
        "supports_usage": True,
        "supports_effort": True,
        "default_model": "",
        "model_placeholder": "gemini-4-neon (ou vazio = padrão do agy)",
    },
    "codex": {
        "id": "codex",
        "label": "OpenAI Codex CLI (codex)",
        "short_label": "codex",
        "kind": "cli",
        "description": "Usa o codex exec local com os créditos da sua assinatura ChatGPT/Codex.",
        "supports_usage": False,
        "supports_effort": True,
        "default_model": "",
        "model_placeholder": "gpt-5-codex / o4-mini (vazio = padrão do codex)",
    },
    "claude": {
        "id": "claude",
        "label": "Claude Code CLI (claude)",
        "short_label": "claude",
        "kind": "cli",
        "description": "Usa o claude -p local com os créditos da sua assinatura Claude Pro/Max.",
        "supports_usage": False,
        "supports_effort": True,
        "default_model": "",
        "model_placeholder": "sonnet / opus (vazio = padrão do claude)",
    },
    "gemini_api": {
        "id": "gemini_api",
        "label": "Google Gemini API",
        "short_label": "Gemini API",
        "kind": "api",
        "description": "Chamada HTTP direta à API do Google AI Studio com sua chave.",
        "supports_usage": False,
        "supports_effort": False,
        "default_model": "gemini-2.5-flash",
        "model_placeholder": "gemini-2.5-flash ou gemini-2.5-pro",
    },
    "openai_api": {
        "id": "openai_api",
        "label": "OpenAI API (ou compatível)",
        "short_label": "OpenAI API",
        "kind": "api",
        "description": "API oficial da OpenAI ou qualquer endpoint compatível (OpenRouter, Ollama, DeepSeek).",
        "supports_usage": False,
        "supports_effort": True,
        "default_model": "gpt-4.1-mini",
        "model_placeholder": "gpt-4.1-mini, gpt-4.1, o4-mini...",
    },
    "anthropic_api": {
        "id": "anthropic_api",
        "label": "Anthropic API (Claude)",
        "short_label": "Anthropic API",
        "kind": "api",
        "description": "Chamada HTTP direta à Messages API da Anthropic com sua chave.",
        "supports_usage": False,
        "supports_effort": False,
        "default_model": "claude-sonnet-4-5",
        "model_placeholder": "claude-sonnet-4-5, claude-haiku-4-5...",
    },
}


@dataclass(frozen=True)
class ContactInfo:
    """Dados fixos do cabeçalho do currículo (lidos do .env, nunca alterados pela IA)."""

    nome: str = "Seu Nome"
    email: str = "seu.email@exemplo.com"
    linkedin_url: str = ""
    linkedin_label: str = ""
    github_url: str = ""
    github_label: str = ""
    localizacao_pt: str = ""
    localizacao_en: str = ""


@dataclass(frozen=True)
class EffortPreferences:
    """Preferências persistidas em preferences.json (provider, esforço, modelos, chaves e pastas)."""

    score_effort: str
    tailor_effort: str
    profile_dir: str = ""
    pdf_output_dir: str = ""
    ai_provider: str = "agy"
    agy_model: str = ""
    codex_model: str = ""
    claude_model: str = ""
    gemini_api_model: str = ""
    openai_api_model: str = ""
    anthropic_api_model: str = ""
    openai_base_url: str = ""
    gemini_api_key: str = ""
    openai_api_key: str = ""
    anthropic_api_key: str = ""


@dataclass(frozen=True)
class ResolvedAIConfig:
    """Configuração efetiva do provider de IA para uma chamada específica."""

    provider: str
    provider_label: str
    short_label: str
    kind: str
    model: str
    effort: str
    binary: str
    api_key: str
    base_url: str
    timeout: int


@dataclass(frozen=True)
class Settings:
    project_dir: Path
    profile_dir: Path
    outputs_dir: Path
    templates_dir: Path
    preferences_path: Path
    agy_bin: str
    agy_model: str
    agy_score_effort: str
    agy_tailor_effort: str
    agy_timeout: int
    contact: ContactInfo
    ai_provider: str = "agy"
    codex_bin: str = "codex"
    codex_model: str = ""
    claude_bin: str = "claude"
    claude_model: str = ""
    gemini_api_key: str = ""
    gemini_api_model: str = "gemini-2.5-flash"
    openai_api_key: str = ""
    openai_api_model: str = "gpt-4.1-mini"
    openai_base_url: str = DEFAULT_OPENAI_BASE_URL
    anthropic_api_key: str = ""
    anthropic_api_model: str = "claude-sonnet-4-5"
    job_max_workers: int = 2


_prefs_cache_lock = threading.Lock()
_prefs_cache: dict[Path, tuple[tuple[int, int, str, str, str], EffortPreferences]] = {}


def _normalize_effort(value: str, fallback: str) -> str:
    cleaned = (value or "").strip().lower()
    return cleaned if cleaned in VALID_EFFORTS else fallback


def _normalize_provider(value: str, fallback: str = "agy") -> str:
    cleaned = (value or "").strip().lower()
    return cleaned if cleaned in VALID_PROVIDERS else fallback


def _normalize_dir_str(value: str | None) -> str:
    cleaned = (value or "").strip()
    if not cleaned:
        return ""
    return str(Path(cleaned).expanduser())


def _normalize_base_url(value: str | None) -> str:
    cleaned = (value or "").strip().rstrip("/")
    if not cleaned:
        return ""
    if not cleaned.startswith(("http://", "https://")):
        raise ValueError("A Base URL da API precisa começar com http:// ou https://.")
    return cleaned


def mask_api_key(key: str) -> str:
    cleaned = (key or "").strip()
    if not cleaned:
        return ""
    if len(cleaned) <= 8:
        return "••••"
    return f"{cleaned[:4]}…{cleaned[-4:]}"


def strip_effort_suffix(model: str) -> str:
    """Remove sufixo de esforço (-low, -medium, -high, -xhigh) para exibir/salvar só a família do modelo."""
    cleaned = (model or "").strip()
    if not cleaned:
        return ""
    for suffix in _EFFORT_SUFFIXES:
        if cleaned.endswith(suffix):
            return cleaned[: -len(suffix)]
    return cleaned


def resolve_model_for_effort(base_model: str, effort: str) -> str:
    """
    Combina a família do modelo do `agy` com o esforço escolhido
    (ex: gemini-4-neon + high -> gemini-4-neon-high; gemini-4-neon-medium + low -> gemini-4-neon-low).
    Se base_model estiver vazio, retorna '' para o `agy` usar --effort.
    """
    family = strip_effort_suffix(base_model)
    if not family:
        return ""
    norm_effort = _normalize_effort(effort, "medium")
    return f"{family}-{norm_effort}"


def load_effort_preferences(settings: Settings) -> EffortPreferences:
    """Lê preferências salvas em preferences.json (com cache por mtime/tamanho), caindo nos padrões do .env."""
    default_score = _normalize_effort(settings.agy_score_effort, "low")
    default_tailor = _normalize_effort(settings.agy_tailor_effort, "medium")
    default_provider = _normalize_provider(settings.ai_provider, "agy")

    defaults = EffortPreferences(
        score_effort=default_score,
        tailor_effort=default_tailor,
        profile_dir="",
        pdf_output_dir="",
        ai_provider=default_provider,
    )

    pref_path = settings.preferences_path
    try:
        st = pref_path.stat()
    except OSError:
        with _prefs_cache_lock:
            _prefs_cache.pop(pref_path.resolve(), None)
        return defaults

    resolved_path = pref_path.resolve()
    cache_key = (st.st_mtime_ns, st.st_size, default_score, default_tailor, default_provider)
    with _prefs_cache_lock:
        cached = _prefs_cache.get(resolved_path)
        if cached is not None and cached[0] == cache_key:
            return cached[1]

    try:
        raw = json.loads(pref_path.read_text(encoding="utf-8"))
        prefs = EffortPreferences(
            score_effort=_normalize_effort(raw.get("score_effort", ""), default_score),
            tailor_effort=_normalize_effort(raw.get("tailor_effort", ""), default_tailor),
            profile_dir=_normalize_dir_str(raw.get("profile_dir", "")),
            pdf_output_dir=_normalize_dir_str(raw.get("pdf_output_dir", "")),
            ai_provider=_normalize_provider(raw.get("ai_provider", ""), default_provider),
            agy_model=str(raw.get("agy_model") or "").strip(),
            codex_model=str(raw.get("codex_model") or "").strip(),
            claude_model=str(raw.get("claude_model") or "").strip(),
            gemini_api_model=str(raw.get("gemini_api_model") or "").strip(),
            openai_api_model=str(raw.get("openai_api_model") or "").strip(),
            anthropic_api_model=str(raw.get("anthropic_api_model") or "").strip(),
            openai_base_url=str(raw.get("openai_base_url") or "").strip().rstrip("/"),
            gemini_api_key=str(raw.get("gemini_api_key") or "").strip(),
            openai_api_key=str(raw.get("openai_api_key") or "").strip(),
            anthropic_api_key=str(raw.get("anthropic_api_key") or "").strip(),
        )
    except Exception:
        return defaults

    with _prefs_cache_lock:
        _prefs_cache[resolved_path] = (cache_key, prefs)
    return prefs


def resolve_profile_dir(
    settings: Settings,
    prefs: EffortPreferences | None = None,
) -> Path:
    """Retorna a pasta de perfil ativa (prioriza preferences.json e cai no .env)."""
    active_prefs = prefs if prefs is not None else load_effort_preferences(settings)
    if active_prefs.profile_dir:
        return Path(active_prefs.profile_dir).expanduser()
    return settings.profile_dir


def resolve_pdf_output_dir(
    settings: Settings,
    prefs: EffortPreferences | None = None,
) -> Path | None:
    """Retorna a pasta padrão configurada para salvar os PDFs, ou None se não configurada."""
    active_prefs = prefs if prefs is not None else load_effort_preferences(settings)
    if not active_prefs.pdf_output_dir:
        return None
    return Path(active_prefs.pdf_output_dir).expanduser()


def get_cli_availability(settings: Settings) -> dict[str, bool]:
    """Verifica quais CLIs locais estão instalados e acessíveis no PATH."""
    return {
        "agy": shutil.which(settings.agy_bin) is not None,
        "codex": shutil.which(settings.codex_bin) is not None,
        "claude": shutil.which(settings.claude_bin) is not None,
    }


def resolve_api_key(provider: str, settings: Settings, prefs: EffortPreferences | None = None) -> tuple[str, str]:
    """Retorna (chave_efetiva, origem: 'ui' | 'env' | 'none') para um provider de API."""
    active_prefs = prefs if prefs is not None else load_effort_preferences(settings)
    if provider == "gemini_api":
        if active_prefs.gemini_api_key:
            return active_prefs.gemini_api_key, "ui"
        if settings.gemini_api_key:
            return settings.gemini_api_key, "env"
        return "", "none"
    if provider == "openai_api":
        if active_prefs.openai_api_key:
            return active_prefs.openai_api_key, "ui"
        if settings.openai_api_key:
            return settings.openai_api_key, "env"
        return "", "none"
    if provider == "anthropic_api":
        if active_prefs.anthropic_api_key:
            return active_prefs.anthropic_api_key, "ui"
        if settings.anthropic_api_key:
            return settings.anthropic_api_key, "env"
        return "", "none"
    return "", "none"


def resolve_provider_model(
    provider: str,
    settings: Settings,
    prefs: EffortPreferences | None = None,
) -> str:
    """Retorna o modelo base configurado para o provider (UI -> .env -> default do catálogo)."""
    active_prefs = prefs if prefs is not None else load_effort_preferences(settings)
    if provider == "agy":
        return strip_effort_suffix(active_prefs.agy_model or settings.agy_model)
    if provider == "codex":
        return active_prefs.codex_model or settings.codex_model
    if provider == "claude":
        return active_prefs.claude_model or settings.claude_model
    if provider == "gemini_api":
        return active_prefs.gemini_api_model or settings.gemini_api_model or PROVIDER_CATALOG["gemini_api"]["default_model"]
    if provider == "openai_api":
        return active_prefs.openai_api_model or settings.openai_api_model or PROVIDER_CATALOG["openai_api"]["default_model"]
    if provider == "anthropic_api":
        return active_prefs.anthropic_api_model or settings.anthropic_api_model or PROVIDER_CATALOG["anthropic_api"]["default_model"]
    return ""


def resolve_active_ai_config(
    settings: Settings,
    *,
    effort: str = "medium",
    provider_override: str | None = None,
    prefs: EffortPreferences | None = None,
) -> ResolvedAIConfig:
    """Monta a configuração efetiva (provider, modelo, binário/chave, base_url) para a execução."""
    active_prefs = prefs if prefs is not None else load_effort_preferences(settings)
    provider = _normalize_provider(provider_override or active_prefs.ai_provider, "agy")
    meta = PROVIDER_CATALOG[provider]
    norm_effort = _normalize_effort(effort, "medium")

    base_model = resolve_provider_model(provider, settings, active_prefs)
    if provider == "agy":
        effective_model = resolve_model_for_effort(base_model, norm_effort)
        binary = settings.agy_bin
    elif provider == "codex":
        effective_model = base_model
        binary = settings.codex_bin
    elif provider == "claude":
        effective_model = base_model
        binary = settings.claude_bin
    else:
        effective_model = base_model
        binary = ""

    api_key, _ = resolve_api_key(provider, settings, active_prefs)
    base_url = (
        active_prefs.openai_base_url or settings.openai_base_url or DEFAULT_OPENAI_BASE_URL
        if provider == "openai_api"
        else ""
    )

    return ResolvedAIConfig(
        provider=provider,
        provider_label=str(meta["label"]),
        short_label=str(meta["short_label"]),
        kind=str(meta["kind"]),
        model=effective_model,
        effort=norm_effort,
        binary=binary,
        api_key=api_key,
        base_url=base_url.rstrip("/"),
        timeout=settings.agy_timeout,
    )


def format_model_hint(config: ResolvedAIConfig) -> str:
    """Texto curto exibido no modal de configurações indicando o modelo efetivo de uma etapa."""
    if config.model:
        if config.provider in ("codex", "claude"):
            return f"{config.model} ({config.effort})"
        return config.model
    return f"padrão ({config.effort})"


def save_effort_preferences(
    score_effort: str,
    tailor_effort: str,
    settings: Settings,
    *,
    profile_dir: str | None = None,
    pdf_output_dir: str | None = None,
    ai_provider: str | None = None,
    agy_model: str | None = None,
    codex_model: str | None = None,
    claude_model: str | None = None,
    gemini_api_model: str | None = None,
    openai_api_model: str | None = None,
    anthropic_api_model: str | None = None,
    openai_base_url: str | None = None,
    gemini_api_key: str | None = None,
    openai_api_key: str | None = None,
    anthropic_api_key: str | None = None,
    clear_gemini_api_key: bool = False,
    clear_openai_api_key: bool = False,
    clear_anthropic_api_key: bool = False,
) -> EffortPreferences:
    """Valida e persiste preferências de IA, chaves opcionais e pastas padrão em preferences.json."""
    score = (score_effort or "").strip().lower()
    tailor = (tailor_effort or "").strip().lower()
    if score not in VALID_EFFORTS or tailor not in VALID_EFFORTS:
        raise ValueError(f"Esforço inválido. Use um de: {', '.join(VALID_EFFORTS)}.")

    current = load_effort_preferences(settings)

    if ai_provider is None:
        resolved_provider = current.ai_provider
    else:
        cand_provider = ai_provider.strip().lower()
        if cand_provider not in VALID_PROVIDERS:
            raise ValueError(
                f"Provider inválido '{ai_provider}'. Use um de: {', '.join(VALID_PROVIDERS)}."
            )
        resolved_provider = cand_provider

    resolved_profile = (
        current.profile_dir if profile_dir is None else _normalize_dir_str(profile_dir)
    )
    resolved_pdf_out = (
        current.pdf_output_dir if pdf_output_dir is None else _normalize_dir_str(pdf_output_dir)
    )

    if resolved_pdf_out:
        out_path = Path(resolved_pdf_out)
        if out_path.exists() and not out_path.is_dir():
            raise ValueError("A pasta destino dos PDFs aponta para um arquivo, não uma pasta.")
        try:
            out_path.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise ValueError(f"Não foi possível criar/acessar a pasta destino dos PDFs: {exc}") from exc

    resolved_base_url = (
        current.openai_base_url
        if openai_base_url is None
        else _normalize_base_url(openai_base_url)
    )

    def _next_str(new_val: str | None, old_val: str) -> str:
        return old_val if new_val is None else new_val.strip()

    def _next_secret(new_val: str | None, old_val: str, clear_flag: bool) -> str:
        if clear_flag:
            return ""
        if new_val is None or not new_val.strip():
            return old_val
        return new_val.strip()

    prefs = EffortPreferences(
        score_effort=score,
        tailor_effort=tailor,
        profile_dir=resolved_profile,
        pdf_output_dir=resolved_pdf_out,
        ai_provider=resolved_provider,
        agy_model=(
            strip_effort_suffix(current.agy_model)
            if agy_model is None
            else strip_effort_suffix(agy_model)
        ),
        codex_model=_next_str(codex_model, current.codex_model),
        claude_model=_next_str(claude_model, current.claude_model),
        gemini_api_model=_next_str(gemini_api_model, current.gemini_api_model),
        openai_api_model=_next_str(openai_api_model, current.openai_api_model),
        anthropic_api_model=_next_str(anthropic_api_model, current.anthropic_api_model),
        openai_base_url=resolved_base_url,
        gemini_api_key=_next_secret(gemini_api_key, current.gemini_api_key, clear_gemini_api_key),
        openai_api_key=_next_secret(openai_api_key, current.openai_api_key, clear_openai_api_key),
        anthropic_api_key=_next_secret(
            anthropic_api_key, current.anthropic_api_key, clear_anthropic_api_key
        ),
    )

    payload: dict[str, str] = {
        "ai_provider": prefs.ai_provider,
        "score_effort": prefs.score_effort,
        "tailor_effort": prefs.tailor_effort,
        "profile_dir": prefs.profile_dir,
        "pdf_output_dir": prefs.pdf_output_dir,
    }
    for key in (
        "agy_model",
        "codex_model",
        "claude_model",
        "gemini_api_model",
        "openai_api_model",
        "anthropic_api_model",
        "openai_base_url",
        "gemini_api_key",
        "openai_api_key",
        "anthropic_api_key",
    ):
        val = getattr(prefs, key)
        if val:
            payload[key] = val

    settings.preferences_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = settings.preferences_path.with_name(f".{settings.preferences_path.name}.tmp")
    tmp_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    has_secrets = any((prefs.gemini_api_key, prefs.openai_api_key, prefs.anthropic_api_key))
    if has_secrets:
        try:
            os.chmod(tmp_path, 0o600)
        except OSError:
            pass
    os.replace(tmp_path, settings.preferences_path)
    with _prefs_cache_lock:
        _prefs_cache.pop(settings.preferences_path.resolve(), None)
    return prefs


def _derive_url_label(url: str) -> str:
    cleaned = (url or "").strip().rstrip("/")
    for prefix in ("https://www.", "http://www.", "https://", "http://"):
        if cleaned.lower().startswith(prefix):
            return cleaned[len(prefix):]
    return cleaned


def _load_contact_from_env() -> ContactInfo:
    nome = os.getenv("CONTACT_NAME", "Seu Nome").strip() or "Seu Nome"
    email = os.getenv("CONTACT_EMAIL", "seu.email@exemplo.com").strip()
    linkedin_url = os.getenv("CONTACT_LINKEDIN_URL", "").strip()
    linkedin_label = os.getenv("CONTACT_LINKEDIN_LABEL", "").strip() or _derive_url_label(linkedin_url)
    github_url = os.getenv("CONTACT_GITHUB_URL", "").strip()
    github_label = os.getenv("CONTACT_GITHUB_LABEL", "").strip() or _derive_url_label(github_url)
    loc_pt = os.getenv("CONTACT_LOCATION_PT", "").strip()
    loc_en = os.getenv("CONTACT_LOCATION_EN", "").strip() or loc_pt
    return ContactInfo(
        nome=nome,
        email=email,
        linkedin_url=linkedin_url,
        linkedin_label=linkedin_label,
        github_url=github_url,
        github_label=github_label,
        localizacao_pt=loc_pt,
        localizacao_en=loc_en,
    )


def _parse_job_max_workers() -> int:
    raw = os.getenv("JOB_MAX_WORKERS", "2").strip()
    try:
        val = int(raw)
    except ValueError:
        return 2
    return max(1, min(4, val))


def get_settings() -> Settings:
    raw_profile = os.getenv("PROFILE_DIR", "").strip()
    profile_dir = Path(raw_profile).expanduser() if raw_profile else (PROJECT_DIR / "profile")

    return Settings(
        project_dir=PROJECT_DIR,
        profile_dir=profile_dir,
        outputs_dir=PROJECT_DIR / "outputs",
        templates_dir=PROJECT_DIR / "templates",
        preferences_path=PROJECT_DIR / "preferences.json",
        agy_bin=os.getenv("AGY_BIN", "agy").strip() or "agy",
        agy_model=os.getenv("AGY_MODEL", "").strip(),
        agy_score_effort=os.getenv("AGY_SCORE_EFFORT", "low"),
        agy_tailor_effort=os.getenv("AGY_TAILOR_EFFORT", "medium"),
        agy_timeout=int(os.getenv("AGY_TIMEOUT", "240")),
        contact=_load_contact_from_env(),
        ai_provider=_normalize_provider(os.getenv("AI_PROVIDER", "agy"), "agy"),
        codex_bin=os.getenv("CODEX_BIN", "codex").strip() or "codex",
        codex_model=os.getenv("CODEX_MODEL", "").strip(),
        claude_bin=os.getenv("CLAUDE_BIN", "claude").strip() or "claude",
        claude_model=os.getenv("CLAUDE_MODEL", "").strip(),
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        gemini_api_model=os.getenv("GEMINI_API_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash",
        openai_api_key=os.getenv("OPENAI_API_KEY", "").strip(),
        openai_api_model=os.getenv("OPENAI_API_MODEL", "gpt-4.1-mini").strip() or "gpt-4.1-mini",
        openai_base_url=(
            os.getenv("OPENAI_BASE_URL", DEFAULT_OPENAI_BASE_URL).strip().rstrip("/")
            or DEFAULT_OPENAI_BASE_URL
        ),
        anthropic_api_key=os.getenv("ANTHROPIC_API_KEY", "").strip(),
        anthropic_api_model=(
            os.getenv("ANTHROPIC_API_MODEL", "claude-sonnet-4-5").strip() or "claude-sonnet-4-5"
        ),
        job_max_workers=_parse_job_max_workers(),
    )
