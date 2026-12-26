from __future__ import annotations

import json
import os
import re
import shutil
import threading
import time
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal

from src.config import Settings
from src.events import event_hub
from src.schemas import AnaliseVaga, CurriculoAdaptado

RunStatus = Literal["queued", "analyzing", "generating", "ready", "error"]
BUSY_STATUSES: frozenset[str] = frozenset({"queued", "analyzing", "generating"})

_SAFE_ID_RE = re.compile(r"^[a-zA-Z0-9_-]+$")
_create_lock = threading.Lock()


@dataclass(frozen=True)
class RunSummary:
    run_id: str
    created_at: str
    updated_at: str
    status: RunStatus
    progress_percent: int
    progress_message: str
    started_at: float | None
    error_message: str | None
    empresa: str
    cargo: str
    idioma_vaga: str
    nota_geral: int | None
    veredito: str | None
    has_analysis: bool
    has_resume: bool
    pdf_pages: int | None

    @property
    def is_busy(self) -> bool:
        return self.status in BUSY_STATUSES

    @property
    def is_initial_loading(self) -> bool:
        """True apenas durante a análise inicial (quando o clique na sidebar fica travado)."""
        return self.is_busy and not self.has_analysis


@dataclass(frozen=True)
class RunRecord:
    run_id: str
    folder: Path
    created_at: str
    updated_at: str
    status: RunStatus
    progress_percent: int
    progress_message: str
    started_at: float | None
    error_message: str | None
    label: str
    empresa_informada: str
    vaga_texto: str
    analise: AnaliseVaga | None
    curriculo: CurriculoAdaptado | None
    pdf_pages: int | None
    exported_pdf_path: str | None = None
    exported_cover_pdf_path: str | None = None

    @property
    def is_busy(self) -> bool:
        return self.status in BUSY_STATUSES

    @property
    def has_resume(self) -> bool:
        return self.curriculo is not None and (self.folder / "curriculo.pdf").exists()


def _atomic_write(path: Path, content: str) -> None:
    """Grava arquivo de forma atômica (temp + replace) para nunca deixar JSON corrompido."""
    tmp_path = path.with_name(f".{path.name}.tmp")
    tmp_path.write_text(content, encoding="utf-8")
    os.replace(tmp_path, path)


def _slugify(text: str, max_len: int = 28) -> str:
    normalized = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", normalized.lower()).strip("-")
    return (slug[:max_len].strip("-")) or "vaga"


def _extract_label(vaga_texto: str) -> str:
    """Pega a 1ª linha útil da vaga para exibir na barra lateral enquanto a IA ainda analisa."""
    for line in vaga_texto.splitlines():
        clean = line.strip(" -•*#:")
        if len(clean) >= 3:
            return clean[:60]
    return "Nova vaga"


def _resolve_run_dir(run_id: str, settings: Settings) -> Path:
    if not _SAFE_ID_RE.match(run_id):
        raise ValueError(f"ID inválido: {run_id}")
    folder = (settings.outputs_dir / run_id).resolve()
    if folder.parent != settings.outputs_dir.resolve():
        raise ValueError("Caminho inválido.")
    return folder


def _read_meta(folder: Path) -> dict:
    meta_path = folder / "meta.json"
    if not meta_path.exists():
        return {}
    try:
        return json.loads(meta_path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _write_meta(folder: Path, meta: dict) -> None:
    _atomic_write(folder / "meta.json", json.dumps(meta, ensure_ascii=False, indent=2))


def create_pending_run(
    vaga_texto: str,
    settings: Settings,
    *,
    empresa: str = "",
) -> str:
    """Cria imediatamente uma pasta em outputs/ no estado 'queued' antes da IA terminar."""
    empresa_clean = empresa.strip()[:80]
    label = _extract_label(vaga_texto)
    now = datetime.now()
    slug_parts = [now.strftime("%Y-%m-%d_%H%M%S")]
    if empresa_clean:
        slug_parts.append(_slugify(empresa_clean, 20))
    slug_parts.append(_slugify(label, 28))
    base_id = "-".join(slug_parts)

    with _create_lock:
        settings.outputs_dir.mkdir(parents=True, exist_ok=True)
        run_id = base_id
        counter = 2
        while (settings.outputs_dir / run_id).exists():
            run_id = f"{base_id}-{counter}"
            counter += 1
        folder = settings.outputs_dir / run_id
        folder.mkdir(parents=True, exist_ok=False)

    _atomic_write(folder / "vaga.txt", vaga_texto.strip() + "\n")
    _write_meta(
        folder,
        {
            "run_id": run_id,
            "label": label,
            "empresa_informada": empresa_clean,
            "created_at": now.strftime("%d/%m/%Y %H:%M"),
            "updated_at": str(int(time.time())),
            "status": "queued",
            "progress_percent": 5,
            "progress_message": "Na fila aguardando início...",
            "started_at": time.time(),
            "error_message": None,
            "pdf_pages": None,
        },
    )
    event_hub.publish()
    return run_id


def create_run(vaga_texto: str, analise: AnaliseVaga, settings: Settings) -> str:
    """Cria uma análise já pronta (usado em testes ou chamadas síncronas)."""
    now = datetime.now()
    base_id = (
        f"{now.strftime('%Y-%m-%d_%H%M%S')}"
        f"-{_slugify(analise.empresa, 20)}"
        f"-{_slugify(analise.cargo, 28)}"
    )
    with _create_lock:
        settings.outputs_dir.mkdir(parents=True, exist_ok=True)
        run_id = base_id
        counter = 2
        while (settings.outputs_dir / run_id).exists():
            run_id = f"{base_id}-{counter}"
            counter += 1
        folder = settings.outputs_dir / run_id
        folder.mkdir(parents=True, exist_ok=False)

    _atomic_write(folder / "vaga.txt", vaga_texto.strip() + "\n")
    _atomic_write(folder / "analise.json", analise.model_dump_json(indent=2))
    _write_meta(
        folder,
        {
            "run_id": run_id,
            "label": analise.cargo,
            "created_at": now.strftime("%d/%m/%Y %H:%M"),
            "updated_at": str(int(time.time())),
            "status": "ready",
            "progress_percent": 100,
            "progress_message": "Concluído",
            "started_at": None,
            "error_message": None,
            "pdf_pages": None,
        },
    )
    event_hub.publish()
    return run_id


def set_run_status(
    run_id: str,
    status: RunStatus,
    settings: Settings,
    *,
    progress_percent: int | None = None,
    progress_message: str | None = None,
    error_message: str | None = None,
    reset_timer: bool = False,
) -> None:
    """Atualiza status, barra de progresso e mensagem no meta.json."""
    folder = _resolve_run_dir(run_id, settings)
    if not folder.exists():
        return
    meta = _read_meta(folder)
    meta["status"] = status
    meta["updated_at"] = str(int(time.time()))
    if progress_percent is not None:
        meta["progress_percent"] = max(0, min(100, int(progress_percent)))
    if progress_message is not None:
        meta["progress_message"] = progress_message
    if reset_timer:
        meta["started_at"] = time.time()
    elif status in ("ready", "error"):
        meta["started_at"] = None
    if status == "error":
        meta["error_message"] = error_message or "Erro ao processar vaga."
    elif status in ("queued", "analyzing", "generating", "ready"):
        meta["error_message"] = None
    _write_meta(folder, meta)
    event_hub.publish()


def update_job_text(run_id: str, vaga_texto: str, settings: Settings) -> None:
    """Atualiza vaga.txt quando o usuário corrige ou completa a descrição."""
    folder = _resolve_run_dir(run_id, settings)
    _atomic_write(folder / "vaga.txt", vaga_texto.strip() + "\n")
    meta = _read_meta(folder)
    if not (folder / "analise.json").exists():
        meta["label"] = _extract_label(vaga_texto)
    meta["updated_at"] = str(int(time.time()))
    _write_meta(folder, meta)
    event_hub.publish()


def update_analysis(run_id: str, analise: AnaliseVaga, settings: Settings) -> None:
    """Salva analise.json e marca a análise como pronta."""
    folder = _resolve_run_dir(run_id, settings)
    _atomic_write(folder / "analise.json", analise.model_dump_json(indent=2))
    meta = _read_meta(folder)
    meta["label"] = analise.cargo
    meta["status"] = "ready"
    meta["progress_percent"] = 100
    meta["progress_message"] = "Análise concluída"
    meta["started_at"] = None
    meta["error_message"] = None
    meta["updated_at"] = str(int(time.time()))
    _write_meta(folder, meta)
    event_hub.publish()


def save_resume_data(
    run_id: str,
    curriculo: CurriculoAdaptado,
    pdf_pages: int,
    settings: Settings,
    *,
    exported_pdf_path: Path | None = None,
    exported_cover_pdf_path: Path | None = None,
) -> None:
    """Salva curriculo.json, cover-letter.txt, contagem de páginas e marca como pronto."""
    folder = _resolve_run_dir(run_id, settings)
    _atomic_write(folder / "curriculo.json", curriculo.model_dump_json(indent=2))
    if curriculo.cover_letter.strip():
        header = (
            f"Assunto: {curriculo.cover_letter_assunto.strip()}\n\n"
            if curriculo.cover_letter_assunto.strip()
            else ""
        )
        _atomic_write(
            folder / "cover-letter.txt",
            header + curriculo.cover_letter.strip() + "\n",
        )
    meta = _read_meta(folder)
    meta["pdf_pages"] = pdf_pages
    if exported_pdf_path is not None:
        meta["exported_pdf_path"] = str(exported_pdf_path)
    if exported_cover_pdf_path is not None:
        meta["exported_cover_pdf_path"] = str(exported_cover_pdf_path)
    meta["status"] = "ready"
    meta["progress_percent"] = 100
    meta["progress_message"] = "Currículo e Cover Letter prontos"
    meta["started_at"] = None
    meta["error_message"] = None
    meta["updated_at"] = str(int(time.time()))
    _write_meta(folder, meta)
    event_hub.publish()


def set_exported_cover_pdf(
    run_id: str,
    exported_path: Path | None,
    settings: Settings,
) -> None:
    """Registra no meta.json o caminho do último PDF de cover letter salvo na pasta do usuário."""
    if exported_path is None:
        return
    folder = _resolve_run_dir(run_id, settings)
    if not folder.exists():
        return
    meta = _read_meta(folder)
    meta["exported_cover_pdf_path"] = str(exported_path)
    meta["updated_at"] = str(int(time.time()))
    _write_meta(folder, meta)
    event_hub.publish()


def update_cover_letter(
    run_id: str,
    cover_text: str,
    settings: Settings,
    *,
    subject: str | None = None,
) -> CurriculoAdaptado:
    """Atualiza o texto da cover letter em curriculo.json e cover-letter.txt."""
    run = load_run(run_id, settings)
    if run.curriculo is None:
        raise FileNotFoundError("Currículo ainda não foi gerado.")

    updated_fields: dict[str, str] = {"cover_letter": cover_text.strip()}
    if subject is not None:
        updated_fields["cover_letter_assunto"] = subject.strip()

    updated = run.curriculo.model_copy(update=updated_fields)
    _atomic_write(run.folder / "curriculo.json", updated.model_dump_json(indent=2))
    header = (
        f"Assunto: {updated.cover_letter_assunto}\n\n"
        if updated.cover_letter_assunto
        else ""
    )
    _atomic_write(run.folder / "cover-letter.txt", header + updated.cover_letter + "\n")
    event_hub.publish()
    return updated


def load_run(run_id: str, settings: Settings) -> RunRecord:
    """Carrega todos os arquivos e status de uma análise salva."""
    folder = _resolve_run_dir(run_id, settings)
    if not folder.exists() or not (folder / "vaga.txt").exists():
        raise FileNotFoundError(f"Análise '{run_id}' não encontrada.")

    vaga_texto = (folder / "vaga.txt").read_text(encoding="utf-8")

    analise_path = folder / "analise.json"
    analise = (
        AnaliseVaga.model_validate_json(analise_path.read_text(encoding="utf-8"))
        if analise_path.exists()
        else None
    )

    curriculo_path = folder / "curriculo.json"
    curriculo = (
        CurriculoAdaptado.model_validate_json(curriculo_path.read_text(encoding="utf-8"))
        if curriculo_path.exists()
        else None
    )

    meta = _read_meta(folder)
    default_status: RunStatus = "ready" if analise is not None else "error"
    status: RunStatus = meta.get("status", default_status)

    return RunRecord(
        run_id=run_id,
        folder=folder,
        created_at=meta.get("created_at", ""),
        updated_at=str(meta.get("updated_at", "")),
        status=status,
        progress_percent=int(meta.get("progress_percent", 100 if status == "ready" else 0)),
        progress_message=str(meta.get("progress_message", "")),
        started_at=meta.get("started_at"),
        error_message=meta.get("error_message"),
        label=meta.get("label") or (analise.cargo if analise else _extract_label(vaga_texto)),
        empresa_informada=str(meta.get("empresa_informada", "")),
        vaga_texto=vaga_texto,
        analise=analise,
        curriculo=curriculo,
        pdf_pages=meta.get("pdf_pages"),
        exported_pdf_path=meta.get("exported_pdf_path"),
        exported_cover_pdf_path=meta.get("exported_cover_pdf_path"),
    )


def list_runs(settings: Settings) -> list[RunSummary]:
    """Lista todas as análises em outputs/ (inclusive as que estão carregando), mais recentes primeiro."""
    if not settings.outputs_dir.exists():
        return []

    items: list[RunSummary] = []
    for folder in sorted(settings.outputs_dir.iterdir(), reverse=True):
        if not folder.is_dir() or not (folder / "vaga.txt").exists():
            continue
        try:
            meta = _read_meta(folder)
            analise_path = folder / "analise.json"
            analise = (
                AnaliseVaga.model_validate_json(analise_path.read_text(encoding="utf-8"))
                if analise_path.exists()
                else None
            )
        except Exception:
            continue

        default_status: RunStatus = "ready" if analise is not None else "error"
        status: RunStatus = meta.get("status", default_status)
        label = meta.get("label") or (analise.cargo if analise else folder.name)
        empresa_informada = str(meta.get("empresa_informada", "")).strip()

        items.append(
            RunSummary(
                run_id=folder.name,
                created_at=meta.get("created_at", ""),
                updated_at=str(meta.get("updated_at", "")),
                status=status,
                progress_percent=int(meta.get("progress_percent", 100 if status == "ready" else 0)),
                progress_message=str(meta.get("progress_message", "")),
                started_at=meta.get("started_at"),
                error_message=meta.get("error_message"),
                empresa=(
                    analise.empresa
                    if analise
                    else (empresa_informada or ("Analisando..." if status in BUSY_STATUSES else "Pendente"))
                ),
                cargo=analise.cargo if analise else label,
                idioma_vaga=analise.idioma_vaga if analise else "",
                nota_geral=analise.nota_geral if analise else None,
                veredito=analise.veredito if analise else None,
                has_analysis=analise is not None,
                has_resume=(folder / "curriculo.pdf").exists(),
                pdf_pages=meta.get("pdf_pages"),
            )
        )
    return items


def delete_run(run_id: str, settings: Settings) -> None:
    folder = _resolve_run_dir(run_id, settings)
    if folder.exists():
        shutil.rmtree(folder)
        event_hub.publish()
