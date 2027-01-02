from __future__ import annotations

import os
import re
import shutil
import subprocess
import threading
import unicodedata
from datetime import datetime
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup, escape
from pypdf import PdfReader

from src.config import Settings, resolve_pdf_output_dir
from src.schemas import AnaliseVaga, CurriculoAdaptado

_MONTHS_PT = (
    "janeiro", "fevereiro", "março", "abril", "maio", "junho",
    "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
)
_MONTHS_EN = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)

LABELS = {
    "pt-br": {
        "doc_title": "Currículo",
        "summary": "Resumo Profissional",
        "skills": "Habilidades Técnicas",
        "experience": "Experiência Profissional",
        "education": "Formação Acadêmica",
        "certifications": "Certificações",
        "languages": "Idiomas",
    },
    "en": {
        "doc_title": "Resume",
        "summary": "Professional Summary",
        "skills": "Technical Skills",
        "experience": "Professional Experience",
        "education": "Education",
        "certifications": "Certifications",
        "languages": "Languages",
    },
}

_BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
_pdf_lock = threading.Lock()
_env_lock = threading.Lock()
_jinja_envs: dict[Path, Environment] = {}
_chrome_bin_cache: str | None = None


def _md_bold_filter(text: str) -> Markup:
    """Converte **negrito** em <strong> com escape seguro de HTML."""
    escaped = str(escape(text))
    converted = _BOLD_RE.sub(r"<strong>\1</strong>", escaped)
    return Markup(converted)


def _get_jinja_env(templates_dir: Path) -> Environment:
    """Reutiliza Environment do Jinja2 (com cache de templates compilados) por pasta."""
    key = templates_dir.resolve()
    with _env_lock:
        env = _jinja_envs.get(key)
        if env is None:
            env = Environment(
                loader=FileSystemLoader(str(key)),
                autoescape=select_autoescape(["html"]),
            )
            env.filters["md_bold"] = _md_bold_filter
            _jinja_envs[key] = env
        return env


def _lower_process_priority(pid: int | None, nice_value: int = 10) -> None:
    """Reduz a prioridade de CPU do subprocesso no Unix para não competir com apps/jogos."""
    if not pid or not hasattr(os, "setpriority"):
        return
    try:
        os.setpriority(os.PRIO_PROCESS, pid, nice_value)
    except (OSError, PermissionError):
        pass


def _find_chrome() -> str:
    global _chrome_bin_cache
    if _chrome_bin_cache and Path(_chrome_bin_cache).exists():
        return _chrome_bin_cache
    for candidate in ("google-chrome", "chromium", "chromium-browser"):
        found = shutil.which(candidate)
        if found:
            _chrome_bin_cache = found
            return found
    raise RuntimeError(
        "Google Chrome ou Chromium não encontrado no PATH para exportar o PDF."
    )


def render_resume_html(
    curriculo: CurriculoAdaptado,
    settings: Settings,
    *,
    compact: bool = False,
) -> str:
    """Renderiza templates/resume.html com os dados estruturados do currículo."""
    env = _get_jinja_env(settings.templates_dir)
    template = env.get_template("resume.html")

    return template.render(
        curriculo=curriculo,
        contact=settings.contact,
        labels=LABELS[curriculo.idioma],
        compact=compact,
    )


def export_pdf(html_path: Path, pdf_path: Path) -> int:
    """Exporta um arquivo HTML para PDF A4 usando Chrome headless (serializado e baixa prioridade)."""
    chrome_bin = _find_chrome()
    cmd = [
        chrome_bin,
        "--headless=new",
        "--disable-gpu",
        "--no-sandbox",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-extensions",
        "--disable-background-networking",
        "--disable-component-update",
        "--disable-default-apps",
        "--disable-sync",
        "--disable-dev-shm-usage",
        "--mute-audio",
        "--no-pdf-header-footer",
        f"--print-to-pdf={pdf_path.resolve()}",
        html_path.resolve().as_uri(),
    ]
    # Serializa o Chrome headless para evitar dois browsers renderizando PDF em CPU ao mesmo tempo
    with _pdf_lock:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        _lower_process_priority(proc.pid, nice_value=10)
        try:
            stdout_text, stderr_text = proc.communicate(timeout=60)
        except subprocess.TimeoutExpired as exc:
            proc.kill()
            proc.communicate()
            raise RuntimeError("Timeout ao exportar PDF com Chrome headless.") from exc

    if proc.returncode != 0 or not pdf_path.exists():
        err = (stderr_text or stdout_text or "").strip()
        raise RuntimeError(f"Erro ao exportar PDF com Chrome headless: {err[:400]}")

    reader = PdfReader(str(pdf_path))
    return len(reader.pages)


def build_resume_files(
    curriculo: CurriculoAdaptado,
    out_dir: Path,
    settings: Settings,
) -> tuple[Path, Path, int]:
    """
    Gera curriculo.html e curriculo.pdf na pasta da vaga.
    Se passar de 1 página, re-renderiza automaticamente no modo compacto.
    """
    html_path = out_dir / "curriculo.html"
    pdf_path = out_dir / "curriculo.pdf"

    html = render_resume_html(curriculo, settings, compact=False)
    html_path.write_text(html, encoding="utf-8")
    pages = export_pdf(html_path, pdf_path)

    if pages > 1:
        html = render_resume_html(curriculo, settings, compact=True)
        html_path.write_text(html, encoding="utf-8")
        pages = export_pdf(html_path, pdf_path)

    return html_path, pdf_path, pages


def _format_date(idioma: str) -> str:
    now = datetime.now()
    if idioma == "en":
        return f"{_MONTHS_EN[now.month - 1]} {now.day}, {now.year}"
    return f"{now.day} de {_MONTHS_PT[now.month - 1]} de {now.year}"


def render_cover_letter_html(
    curriculo: CurriculoAdaptado,
    analise: AnaliseVaga,
    settings: Settings,
    *,
    cover_text: str | None = None,
    subject: str | None = None,
) -> str:
    """Renderiza templates/cover_letter.html no mesmo padrão visual do currículo."""
    text = (cover_text if cover_text is not None else curriculo.cover_letter).strip()
    if not text:
        raise ValueError("Texto da cover letter está vazio.")

    raw_blocks = [b.strip() for b in re.split(r"\n\s*\n", text) if b.strip()]
    paragraphs = [[ln.strip() for ln in block.splitlines() if ln.strip()] for block in raw_blocks]

    env = _get_jinja_env(settings.templates_dir)
    template = env.get_template("cover_letter.html")
    resolved_subject = (
        subject if subject is not None else curriculo.cover_letter_assunto
    ).strip()

    return template.render(
        idioma=curriculo.idioma,
        contact=settings.contact,
        headline_principal=curriculo.headline_principal,
        headline_sub=curriculo.headline_sub,
        empresa=analise.empresa,
        cargo=analise.cargo,
        subject=resolved_subject,
        date_str=_format_date(curriculo.idioma),
        paragraphs=paragraphs,
    )


def build_cover_letter_files(
    curriculo: CurriculoAdaptado,
    analise: AnaliseVaga,
    out_dir: Path,
    settings: Settings,
    *,
    cover_text: str | None = None,
    subject: str | None = None,
) -> tuple[Path, Path, int]:
    """Gera cover-letter.html e cover-letter.pdf na pasta da vaga via Chrome headless."""
    html_path = out_dir / "cover-letter.html"
    pdf_path = out_dir / "cover-letter.pdf"

    html = render_cover_letter_html(
        curriculo, analise, settings, cover_text=cover_text, subject=subject
    )
    html_path.write_text(html, encoding="utf-8")
    pages = export_pdf(html_path, pdf_path)
    return html_path, pdf_path, pages


def safe_filename(text: str) -> str:
    norm = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-zA-Z0-9]+", "-", norm).strip("-") or "Vaga"


def resume_pdf_filename(analise: AnaliseVaga, candidate_name: str = "") -> str:
    prefix = safe_filename(candidate_name) if candidate_name.strip() else "Curriculo"
    empresa_slug = safe_filename(analise.empresa)
    lang_tag = "EN" if analise.idioma_vaga == "en" else "PT-BR"
    return f"{prefix}-Curriculo-{empresa_slug}-{lang_tag}.pdf"


def cover_letter_pdf_filename(analise: AnaliseVaga, candidate_name: str = "") -> str:
    prefix = safe_filename(candidate_name) if candidate_name.strip() else "Candidato"
    empresa_slug = safe_filename(analise.empresa)
    lang_tag = "EN" if analise.idioma_vaga == "en" else "PT-BR"
    return f"{prefix}-Cover-Letter-{empresa_slug}-{lang_tag}.pdf"


def export_pdf_to_user_dir(
    pdf_path: Path,
    filename: str,
    settings: Settings,
) -> Path | None:
    """Copia o PDF gerado para a pasta padrão do usuário, se estiver configurada."""
    dest_dir = resolve_pdf_output_dir(settings)
    if dest_dir is None or not pdf_path.exists():
        return None
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_path = dest_dir / filename
    tmp_path = dest_dir / f".{filename}.tmp"
    shutil.copy2(pdf_path, tmp_path)
    os.replace(tmp_path, dest_path)
    return dest_path
