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
from src.db import (
    ApplicationStatus,
    VALID_APPLICATION_STATUSES,
    db_path_for,
    delete_run_row,
    ensure_db,
    format_now_br,
    get_indexed_run_ids,
    get_run_row,
    normalize_application_status,
    query_run_rows,
    update_run_status_row,
    upsert_run_row,
)
from src.events import event_hub
from src.schemas import AnaliseVaga, CurriculoAdaptado

RunStatus = Literal["queued", "analyzing", "generating", "ready", "error"]
BUSY_STATUSES: frozenset[str] = frozenset({"queued", "analyzing", "generating"})

_SAFE_ID_RE = re.compile(r"^[a-zA-Z0-9_-]+$")
_create_lock = threading.Lock()
_sync_state_lock = threading.Lock()
_synced_dir_state: dict[Path, tuple[int, int, tuple[int, int] | None]] = {}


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
    application_status: ApplicationStatus = "salva"
    applied_at: str | None = None
    application_updated_at: str | None = None
    application_url: str = ""
    application_notes: str = ""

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
    application_status: ApplicationStatus = "salva"
    applied_at: str | None = None
    application_updated_at: str | None = None
    application_url: str = ""
    application_notes: str = ""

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


def _build_index_row_from_disk(folder: Path) -> dict | None:
    if not folder.is_dir() or not (folder / "vaga.txt").exists():
        return None
    try:
        meta = _read_meta(folder)
        analise_path = folder / "analise.json"
        analise = (
            AnaliseVaga.model_validate_json(analise_path.read_text(encoding="utf-8"))
            if analise_path.exists()
            else None
        )
    except Exception:
        return None

    default_status: RunStatus = "ready" if analise is not None else "error"
    status: RunStatus = meta.get("status", default_status)
    label = meta.get("label") or (analise.cargo if analise else folder.name)
    empresa_informada = str(meta.get("empresa_informada", "")).strip()

    return {
        "run_id": folder.name,
        "created_at": str(meta.get("created_at", "")),
        "updated_at": str(meta.get("updated_at", "")),
        "status": status,
        "progress_percent": int(meta.get("progress_percent", 100 if status == "ready" else 0)),
        "progress_message": str(meta.get("progress_message", "")),
        "started_at": meta.get("started_at"),
        "error_message": meta.get("error_message"),
        "empresa": (
            analise.empresa
            if analise
            else (
                empresa_informada
                or ("Analisando..." if status in BUSY_STATUSES else "Pendente")
            )
        ),
        "cargo": analise.cargo if analise else label,
        "idioma_vaga": analise.idioma_vaga if analise else "",
        "nota_geral": analise.nota_geral if analise else None,
        "veredito": analise.veredito if analise else None,
        "has_analysis": analise is not None,
        "has_resume": (folder / "curriculo.pdf").exists(),
        "pdf_pages": meta.get("pdf_pages"),
        "application_status": normalize_application_status(meta.get("application_status")),
        "applied_at": meta.get("applied_at"),
        "application_updated_at": meta.get("application_updated_at"),
        "application_url": str(meta.get("application_url") or ""),
        "application_notes": str(meta.get("application_notes") or ""),
    }


def _sync_folder_to_db(folder: Path, settings: Settings) -> None:
    row = _build_index_row_from_disk(folder)
    if row is not None:
        upsert_run_row(settings.outputs_dir, row)


def _dir_sync_fingerprint(outputs_dir: Path) -> tuple[int, int, tuple[int, int] | None] | None:
    try:
        dir_st = outputs_dir.stat()
    except OSError:
        return None
    db_file = db_path_for(outputs_dir)
    try:
        db_st = db_file.stat()
        db_ident: tuple[int, int] | None = (db_st.st_dev, db_st.st_ino)
    except OSError:
        db_ident = None
    return (dir_st.st_mtime_ns, dir_st.st_nlink, db_ident)


def _refresh_sync_cache_if_present(outputs_dir: Path) -> None:
    resolved = outputs_dir.resolve()
    with _sync_state_lock:
        if resolved not in _synced_dir_state:
            return
        fp = _dir_sync_fingerprint(outputs_dir)
        if fp is None:
            _synced_dir_state.pop(resolved, None)
        else:
            _synced_dir_state[resolved] = fp


def sync_runs_db(settings: Settings, *, force: bool = False) -> None:
    """Garante sincronia entre pastas em outputs/ e o índice SQLite (skip quando o diretório não mudou)."""
    if not settings.outputs_dir.exists():
        return

    resolved = settings.outputs_dir.resolve()
    if not force:
        current_fp = _dir_sync_fingerprint(settings.outputs_dir)
        if current_fp is not None and current_fp[2] is not None:
            with _sync_state_lock:
                if _synced_dir_state.get(resolved) == current_fp:
                    return

    ensure_db(settings.outputs_dir)
    disk_folders = {
        p.name: p
        for p in settings.outputs_dir.iterdir()
        if p.is_dir() and (p / "vaga.txt").exists()
    }
    indexed_ids = get_indexed_run_ids(settings.outputs_dir)

    for missing_id in disk_folders.keys() - indexed_ids:
        _sync_folder_to_db(disk_folders[missing_id], settings)
    for stale_id in indexed_ids - disk_folders.keys():
        delete_run_row(settings.outputs_dir, stale_id)

    final_fp = _dir_sync_fingerprint(settings.outputs_dir)
    if final_fp is not None:
        with _sync_state_lock:
            _synced_dir_state[resolved] = final_fp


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
            "updated_at": str(int(time.time() * 1000)),
            "status": "queued",
            "progress_percent": 5,
            "progress_message": "Na fila aguardando início...",
            "started_at": time.time(),
            "error_message": None,
            "pdf_pages": None,
            "application_status": "salva",
            "applied_at": None,
            "application_updated_at": None,
            "application_url": "",
            "application_notes": "",
        },
    )
    _sync_folder_to_db(folder, settings)
    _refresh_sync_cache_if_present(settings.outputs_dir)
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
            "updated_at": str(int(time.time() * 1000)),
            "status": "ready",
            "progress_percent": 100,
            "progress_message": "Concluído",
            "started_at": None,
            "error_message": None,
            "pdf_pages": None,
            "application_status": "salva",
            "applied_at": None,
            "application_updated_at": None,
            "application_url": "",
            "application_notes": "",
        },
    )
    _sync_folder_to_db(folder, settings)
    _refresh_sync_cache_if_present(settings.outputs_dir)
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
    """Atualiza status, barra de progresso e mensagem no meta.json e diretamente no SQLite."""
    folder = _resolve_run_dir(run_id, settings)
    if not folder.exists():
        return
    meta = _read_meta(folder)
    meta["status"] = status
    meta["updated_at"] = str(int(time.time() * 1000))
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

    fallback_empresa = "Analisando..." if status in BUSY_STATUSES else "Pendente"
    updated_in_db = update_run_status_row(
        settings.outputs_dir,
        run_id,
        status=status,
        updated_at=str(meta["updated_at"]),
        progress_percent=int(meta.get("progress_percent", 100 if status == "ready" else 0)),
        progress_message=str(meta.get("progress_message", "")),
        started_at=meta.get("started_at"),
        error_message=meta.get("error_message"),
        fallback_empresa=fallback_empresa,
    )
    if not updated_in_db:
        _sync_folder_to_db(folder, settings)
    event_hub.publish()


def update_job_text(run_id: str, vaga_texto: str, settings: Settings) -> None:
    """Atualiza vaga.txt quando o usuário corrige ou completa a descrição."""
    folder = _resolve_run_dir(run_id, settings)
    _atomic_write(folder / "vaga.txt", vaga_texto.strip() + "\n")
    meta = _read_meta(folder)
    if not (folder / "analise.json").exists():
        meta["label"] = _extract_label(vaga_texto)
    meta["updated_at"] = str(int(time.time() * 1000))
    _write_meta(folder, meta)
    _sync_folder_to_db(folder, settings)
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
    meta["updated_at"] = str(int(time.time() * 1000))
    _write_meta(folder, meta)
    _sync_folder_to_db(folder, settings)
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
    meta["updated_at"] = str(int(time.time() * 1000))
    _write_meta(folder, meta)
    _sync_folder_to_db(folder, settings)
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
    meta["updated_at"] = str(int(time.time() * 1000))
    _write_meta(folder, meta)
    _sync_folder_to_db(folder, settings)
    event_hub.publish()


def update_application_tracking(
    run_id: str,
    settings: Settings,
    *,
    application_status: str | None = None,
    application_url: str | None = None,
    application_notes: str | None = None,
) -> RunRecord:
    """Atualiza status no funil de candidaturas, link e anotações em meta.json e SQLite."""
    folder = _resolve_run_dir(run_id, settings)
    if not folder.exists() or not (folder / "vaga.txt").exists():
        raise FileNotFoundError(f"Análise '{run_id}' não encontrada.")

    meta = _read_meta(folder)
    current_status = normalize_application_status(meta.get("application_status"))
    now_br = format_now_br()

    if application_status is not None:
        cleaned_status = application_status.strip().lower()
        if cleaned_status not in VALID_APPLICATION_STATUSES:
            raise ValueError(
                f"Status de candidatura inválido '{application_status}'. "
                f"Use um de: {', '.join(VALID_APPLICATION_STATUSES)}."
            )
        meta["application_status"] = cleaned_status
        if cleaned_status == "salva":
            meta["applied_at"] = None
        elif not meta.get("applied_at"):
            meta["applied_at"] = now_br
        if cleaned_status != current_status:
            meta["application_updated_at"] = now_br

    if application_url is not None:
        cleaned_url = application_url.strip()
        if cleaned_url and not cleaned_url.startswith(("http://", "https://")):
            raise ValueError("O link da vaga precisa começar com http:// ou https://.")
        meta["application_url"] = cleaned_url[:500]
        meta["application_updated_at"] = now_br

    if application_notes is not None:
        meta["application_notes"] = application_notes.strip()[:2000]
        meta["application_updated_at"] = now_br

    meta["updated_at"] = str(int(time.time() * 1000))
    _write_meta(folder, meta)
    _sync_folder_to_db(folder, settings)
    event_hub.publish()
    return load_run(run_id, settings)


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
        application_status=normalize_application_status(meta.get("application_status")),
        applied_at=meta.get("applied_at"),
        application_updated_at=meta.get("application_updated_at"),
        application_url=str(meta.get("application_url") or ""),
        application_notes=str(meta.get("application_notes") or ""),
    )


def _row_to_summary(r: dict) -> RunSummary:
    return RunSummary(
        run_id=str(r["run_id"]),
        created_at=str(r["created_at"] or ""),
        updated_at=str(r["updated_at"] or ""),
        status=r["status"],
        progress_percent=int(r["progress_percent"] or 0),
        progress_message=str(r["progress_message"] or ""),
        started_at=r["started_at"],
        error_message=r["error_message"],
        empresa=str(r["empresa"] or ""),
        cargo=str(r["cargo"] or ""),
        idioma_vaga=str(r["idioma_vaga"] or ""),
        nota_geral=r["nota_geral"],
        veredito=r["veredito"],
        has_analysis=bool(r["has_analysis"]),
        has_resume=bool(r["has_resume"]),
        pdf_pages=r["pdf_pages"],
        application_status=normalize_application_status(r.get("application_status")),
        applied_at=r.get("applied_at"),
        application_updated_at=r.get("application_updated_at"),
        application_url=str(r.get("application_url") or ""),
        application_notes=str(r.get("application_notes") or ""),
    )


def get_run_summary(run_id: str, settings: Settings) -> RunSummary | None:
    """Retorna o RunSummary de uma única vaga direto do índice SQLite sem listar todas."""
    try:
        folder = _resolve_run_dir(run_id, settings)
    except ValueError:
        return None
    if not settings.outputs_dir.exists():
        return None
    row = get_run_row(settings.outputs_dir, run_id)
    if row is None and folder.is_dir() and (folder / "vaga.txt").exists():
        _sync_folder_to_db(folder, settings)
        row = get_run_row(settings.outputs_dir, run_id)
    return _row_to_summary(row) if row is not None else None


def list_runs(
    settings: Settings,
    *,
    application_status: str | None = None,
    query: str | None = None,
    min_score: int | None = None,
) -> list[RunSummary]:
    """Lista análises via índice SQLite sincronizado com outputs/, mais recentes primeiro."""
    if not settings.outputs_dir.exists():
        return []

    sync_runs_db(settings)
    rows = query_run_rows(
        settings.outputs_dir,
        application_status=application_status,
        query=query,
        min_score=min_score,
    )
    return [_row_to_summary(r) for r in rows]


def delete_run(run_id: str, settings: Settings) -> None:
    folder = _resolve_run_dir(run_id, settings)
    if folder.exists():
        shutil.rmtree(folder)
    delete_run_row(settings.outputs_dir, run_id)
    _refresh_sync_cache_if_present(settings.outputs_dir)
    event_hub.publish()
