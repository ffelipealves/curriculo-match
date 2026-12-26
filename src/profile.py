from __future__ import annotations

from pathlib import Path

from src.config import Settings, resolve_profile_dir

REQUIRED_FILES = (
    ("CURRÍCULO BASE (PT-BR)", Path("curriculo/pt-br.md")),
    ("CURRÍCULO BASE (EN)", Path("curriculo/en.md")),
    ("BANCO DETALHADO DE EXPERIÊNCIAS E MÉTRICAS", Path("experiencias/detalhes-e-metricas.md")),
)


def validate_profile_dir(profile_dir: Path) -> list[str]:
    """Retorna lista de arquivos obrigatórios ausentes em `profile_dir` (vazio = pasta válida)."""
    if not profile_dir or not profile_dir.exists() or not profile_dir.is_dir():
        return [str(rel) for _, rel in REQUIRED_FILES]
    missing: list[str] = []
    for _, rel_path in REQUIRED_FILES:
        if not (profile_dir / rel_path).is_file():
            missing.append(str(rel_path))
    return missing


def load_profile_text(settings: Settings) -> str:
    """Lê seus arquivos .md originais da pasta ativa e monta um único bloco de contexto para a IA."""
    profile_dir = resolve_profile_dir(settings)
    sections: list[str] = []
    missing: list[str] = []

    for title, rel_path in REQUIRED_FILES:
        full_path = profile_dir / rel_path
        if not full_path.exists():
            missing.append(str(full_path))
            continue
        content = full_path.read_text(encoding="utf-8").strip()
        sections.append(f"=== {title} ({rel_path}) ===\n{content}")

    if missing:
        raise FileNotFoundError(
            "Arquivos base do perfil não encontrados. Configure a pasta do currículo base na engrenagem:\n- "
            + "\n- ".join(missing)
        )

    return "\n\n".join(sections)
