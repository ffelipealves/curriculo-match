from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_DIR / ".env", override=True)

VALID_EFFORTS: tuple[str, ...] = ("low", "medium", "high")
_EFFORT_SUFFIXES: tuple[str, ...] = ("-xhigh", "-high", "-medium", "-low")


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
    """Preferências persistidas em preferences.json (esforço da IA e pastas padrão)."""

    score_effort: str
    tailor_effort: str
    profile_dir: str = ""
    pdf_output_dir: str = ""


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


def _normalize_effort(value: str, fallback: str) -> str:
    cleaned = (value or "").strip().lower()
    return cleaned if cleaned in VALID_EFFORTS else fallback


def _normalize_dir_str(value: str | None) -> str:
    cleaned = (value or "").strip()
    if not cleaned:
        return ""
    return str(Path(cleaned).expanduser())


def resolve_model_for_effort(base_model: str, effort: str) -> str:
    """
    Ajusta o sufixo de esforço do modelo configurado (ex: gemini-4-neon-medium + low -> gemini-4-neon-low).
    Se base_model estiver vazio, retorna '' para o `agy` usar --effort.
    """
    model = (base_model or "").strip()
    if not model:
        return ""
    norm_effort = _normalize_effort(effort, "medium")
    for suffix in _EFFORT_SUFFIXES:
        if model.endswith(suffix):
            return f"{model[:-len(suffix)]}-{norm_effort}"
    return model


def load_effort_preferences(settings: Settings) -> EffortPreferences:
    """Lê preferências salvas em preferences.json, caindo nos padrões do .env."""
    default_score = _normalize_effort(settings.agy_score_effort, "low")
    default_tailor = _normalize_effort(settings.agy_tailor_effort, "medium")

    if not settings.preferences_path.exists():
        return EffortPreferences(
            score_effort=default_score,
            tailor_effort=default_tailor,
            profile_dir="",
            pdf_output_dir="",
        )

    try:
        raw = json.loads(settings.preferences_path.read_text(encoding="utf-8"))
        return EffortPreferences(
            score_effort=_normalize_effort(raw.get("score_effort", ""), default_score),
            tailor_effort=_normalize_effort(raw.get("tailor_effort", ""), default_tailor),
            profile_dir=_normalize_dir_str(raw.get("profile_dir", "")),
            pdf_output_dir=_normalize_dir_str(raw.get("pdf_output_dir", "")),
        )
    except Exception:
        return EffortPreferences(
            score_effort=default_score,
            tailor_effort=default_tailor,
            profile_dir="",
            pdf_output_dir="",
        )


def resolve_profile_dir(settings: Settings) -> Path:
    """Retorna a pasta de perfil ativa (prioriza preferences.json e cai no .env)."""
    prefs = load_effort_preferences(settings)
    if prefs.profile_dir:
        return Path(prefs.profile_dir).expanduser()
    return settings.profile_dir


def resolve_pdf_output_dir(settings: Settings) -> Path | None:
    """Retorna a pasta padrão configurada para salvar os PDFs, ou None se não configurada."""
    prefs = load_effort_preferences(settings)
    if not prefs.pdf_output_dir:
        return None
    return Path(prefs.pdf_output_dir).expanduser()


def save_effort_preferences(
    score_effort: str,
    tailor_effort: str,
    settings: Settings,
    *,
    profile_dir: str | None = None,
    pdf_output_dir: str | None = None,
) -> EffortPreferences:
    """Valida e persiste o esforço escolhido e as pastas padrão em preferences.json."""
    score = (score_effort or "").strip().lower()
    tailor = (tailor_effort or "").strip().lower()
    if score not in VALID_EFFORTS or tailor not in VALID_EFFORTS:
        raise ValueError(f"Esforço inválido. Use um de: {', '.join(VALID_EFFORTS)}.")

    current = load_effort_preferences(settings)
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

    prefs = EffortPreferences(
        score_effort=score,
        tailor_effort=tailor,
        profile_dir=resolved_profile,
        pdf_output_dir=resolved_pdf_out,
    )
    settings.preferences_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = settings.preferences_path.with_name(f".{settings.preferences_path.name}.tmp")
    tmp_path.write_text(
        json.dumps(
            {
                "score_effort": prefs.score_effort,
                "tailor_effort": prefs.tailor_effort,
                "profile_dir": prefs.profile_dir,
                "pdf_output_dir": prefs.pdf_output_dir,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    os.replace(tmp_path, settings.preferences_path)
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


def get_settings() -> Settings:
    raw_profile = os.getenv("PROFILE_DIR", "").strip()
    profile_dir = Path(raw_profile).expanduser() if raw_profile else (PROJECT_DIR / "profile")

    return Settings(
        project_dir=PROJECT_DIR,
        profile_dir=profile_dir,
        outputs_dir=PROJECT_DIR / "outputs",
        templates_dir=PROJECT_DIR / "templates",
        preferences_path=PROJECT_DIR / "preferences.json",
        agy_bin=os.getenv("AGY_BIN", "agy"),
        agy_model=os.getenv("AGY_MODEL", "").strip(),
        agy_score_effort=os.getenv("AGY_SCORE_EFFORT", "low"),
        agy_tailor_effort=os.getenv("AGY_TAILOR_EFFORT", "medium"),
        agy_timeout=int(os.getenv("AGY_TIMEOUT", "240")),
        contact=_load_contact_from_env(),
    )
