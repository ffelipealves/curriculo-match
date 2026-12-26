from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from src.ai import AIError, fetch_usage, run_structured
from src.config import (
    get_settings,
    load_effort_preferences,
    resolve_model_for_effort,
    resolve_profile_dir,
    save_effort_preferences,
)
from src.jobs import job_queue
from src.pdf import (
    build_cover_letter_files,
    cover_letter_pdf_filename,
    export_pdf_to_user_dir,
    resume_pdf_filename,
    safe_filename,
)
from src.profile import validate_profile_dir
from src.prompts import MIN_JOB_CHARS, compute_ats_coverage, sanitize_job_text
from src.storage import (
    RunRecord,
    RunSummary,
    create_pending_run,
    delete_run,
    list_runs,
    load_run,
    set_exported_cover_pdf,
    update_cover_letter,
    update_job_text,
)

settings = get_settings()
app = FastAPI(title="Currículo Match")
templates = Jinja2Templates(directory=str(settings.templates_dir))
static_dir = settings.project_dir / "static"
if static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

# Recupera análises interrompidas caso o servidor tenha sido reiniciado
job_queue.recover_orphaned_runs(settings)

# Deduplicação contra duplo clique / F5 em POSTs + cache leve de cota (60s)
_state_lock = threading.Lock()
_completed_redirects: dict[str, str] = {}
_usage_cache: dict | None = None
_USAGE_TTL_SECONDS = 60.0


def _pick_folder_native(initial_dir: str = "", title: str = "Escolher pasta") -> tuple[str, bool]:
    """Abre o seletor nativo de pastas do sistema operacional. Retorna (caminho, cancelado)."""
    start_path = Path(initial_dir).expanduser() if initial_dir.strip() else Path.home()
    if not start_path.exists() or not start_path.is_dir():
        start_path = Path.home()

    desktop = (os.getenv("XDG_CURRENT_DESKTOP") or "").lower()
    is_kde = bool(os.getenv("KDE_FULL_SESSION")) or "kde" in desktop

    zenity = shutil.which("zenity")
    kdialog = shutil.which("kdialog")
    yad = shutil.which("yad")

    cmd: list[str] | None = None
    if sys.platform == "darwin" and shutil.which("osascript"):
        escaped_title = title.replace('"', '\\"')
        cmd = [
            "osascript",
            "-e",
            f'POSIX path of (choose folder with prompt "{escaped_title}")',
        ]
    elif is_kde and kdialog:
        cmd = [kdialog, "--getexistingdirectory", str(start_path), "--title", title]
    elif zenity:
        cmd = [
            zenity,
            "--file-selection",
            "--directory",
            f"--title={title}",
            f"--filename={str(start_path).rstrip('/')}/",
        ]
    elif kdialog:
        cmd = [kdialog, "--getexistingdirectory", str(start_path), "--title", title]
    elif yad:
        cmd = [
            yad,
            "--file",
            "--directory",
            f"--title={title}",
            f"--filename={str(start_path).rstrip('/')}/",
        ]

    if cmd is not None:
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180, check=False)
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("Tempo esgotado aguardando seleção de pasta.") from exc
        selected = (proc.stdout or "").strip()
        if proc.returncode == 0 and selected:
            return str(Path(selected).expanduser()), False
        # zenity/kdialog retornam código 1 quando o usuário cancela
        if proc.returncode in (1, 5, 252) and not selected:
            stderr = (proc.stderr or "").lower()
            if "cannot open display" in stderr or "no display" in stderr:
                raise RuntimeError("Ambiente gráfico indisponível. Digite o caminho da pasta manualmente.")
            return "", True
        raise RuntimeError(
            (proc.stderr or "").strip()
            or "Não foi possível abrir o seletor de pastas. Digite o caminho manualmente."
        )

    raise RuntimeError(
        "Seletor nativo de pastas não encontrado no sistema. Digite ou cole o caminho da pasta manualmente."
    )


def _serialize_preferences() -> dict:
    prefs = load_effort_preferences(settings)
    effective_profile = resolve_profile_dir(settings)
    missing = validate_profile_dir(effective_profile)
    profile_valid = len(missing) == 0
    pdf_output_dir = prefs.pdf_output_dir
    return {
        "score_effort": prefs.score_effort,
        "tailor_effort": prefs.tailor_effort,
        "score_model": resolve_model_for_effort(settings.agy_model, prefs.score_effort)
        or f"padrão ({prefs.score_effort})",
        "tailor_model": resolve_model_for_effort(settings.agy_model, prefs.tailor_effort)
        or f"padrão ({prefs.tailor_effort})",
        "profile_dir": str(effective_profile),
        "profile_valid": profile_valid,
        "profile_missing": missing,
        "pdf_output_dir": pdf_output_dir,
        "folders_ready": profile_valid and bool(pdf_output_dir),
    }


def _get_duplicate_redirect(submission_id: str) -> str | None:
    sid = submission_id.strip()
    if not sid:
        return None
    with _state_lock:
        return _completed_redirects.get(sid)


def _remember_redirect(submission_id: str, url: str) -> None:
    sid = submission_id.strip()
    if not sid:
        return
    with _state_lock:
        _completed_redirects[sid] = url
        if len(_completed_redirects) > 200:
            oldest = next(iter(_completed_redirects))
            _completed_redirects.pop(oldest, None)


def _is_run_busy(run: RunRecord) -> bool:
    return run.is_busy or job_queue.is_busy(run.run_id)


def _serialize_summary(r: RunSummary) -> dict:
    return {
        "run_id": r.run_id,
        "status": r.status,
        "is_busy": r.is_busy,
        "is_initial_loading": r.is_initial_loading,
        "has_analysis": r.has_analysis,
        "progress_percent": r.progress_percent,
        "progress_message": r.progress_message,
        "started_at": r.started_at,
        "error_message": r.error_message,
        "empresa": r.empresa,
        "cargo": r.cargo,
        "idioma_vaga": r.idioma_vaga,
        "nota_geral": r.nota_geral,
        "veredito": r.veredito,
        "has_resume": r.has_resume,
        "pdf_pages": r.pdf_pages,
    }


def _render_page(
    request: Request,
    *,
    selected: RunRecord | None = None,
    active_tab: str = "score",
    empresa_draft: str = "",
    vaga_draft: str = "",
    edit_vaga_texto: str | None = None,
    error: str | None = None,
    notice: str | None = None,
    status_code: int = 200,
) -> HTMLResponse:
    runs = list_runs(settings)
    has_busy = any(r.is_busy for r in runs)
    prefs = load_effort_preferences(settings)
    pref_data = _serialize_preferences()
    ats_coverage = (
        compute_ats_coverage(selected.analise.palavras_chave_vaga, selected.curriculo)
        if selected and selected.analise and selected.has_resume
        else None
    )

    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "runs": runs,
            "has_busy": has_busy,
            "selected": selected,
            "selected_busy": _is_run_busy(selected) if selected else False,
            "active_tab": active_tab,
            "ats_coverage": ats_coverage,
            "empresa_draft": empresa_draft,
            "vaga_draft": vaga_draft,
            "min_job_chars": MIN_JOB_CHARS,
            "edit_vaga_texto": (
                edit_vaga_texto
                if edit_vaga_texto is not None
                else (selected.vaga_texto if selected else "")
            ),
            "error": error,
            "notice": notice,
            "profile_dir": pref_data["profile_dir"],
            "profile_valid": pref_data["profile_valid"],
            "profile_missing": pref_data["profile_missing"],
            "pdf_output_dir": pref_data["pdf_output_dir"],
            "folders_ready": pref_data["folders_ready"],
            "effort_prefs": prefs,
            "score_model_name": pref_data["score_model"],
            "tailor_model_name": pref_data["tailor_model"],
            "submission_id": uuid.uuid4().hex,
            "server_now": time.time(),
        },
        status_code=status_code,
    )


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> FileResponse:
    return FileResponse(static_dir / "favicon.png", media_type="image/png")


@app.get("/", response_class=HTMLResponse)
def home(request: Request, queued: int = 0) -> HTMLResponse:
    notice = None
    if queued == 1:
        notice = "1 vaga adicionada à fila! Você já pode colar outra abaixo ou acompanhar na barra lateral."
    elif queued > 1:
        notice = f"{queued} vagas adicionadas à fila! Navegue entre elas na barra lateral enquanto processam."
    return _render_page(request, notice=notice)


@app.get("/api/status")
def api_status() -> JSONResponse:
    """Endpoint leve consultado pelo frontend enquanto houver qualquer vaga carregando."""
    runs = list_runs(settings)
    return JSONResponse(
        {
            "now": time.time(),
            "has_busy": any(r.is_busy for r in runs),
            "runs": [_serialize_summary(r) for r in runs],
        },
        headers={"Cache-Control": "no-store"},
    )


@app.get("/api/usage")
def api_usage(refresh: int = 0) -> JSONResponse:
    """Retorna a cota disponível dos modelos no `agy` (com cache leve de 60s)."""
    global _usage_cache
    now = time.time()
    if not refresh:
        with _state_lock:
            if _usage_cache and (now - _usage_cache.get("fetched_at", 0)) < _USAGE_TTL_SECONDS:
                return JSONResponse(_usage_cache, headers={"Cache-Control": "no-store"})

    try:
        data = fetch_usage(settings)
    except AIError as exc:
        return JSONResponse({"error": str(exc)}, status_code=503, headers={"Cache-Control": "no-store"})

    with _state_lock:
        _usage_cache = data
    return JSONResponse(data, headers={"Cache-Control": "no-store"})


@app.get("/api/preferences")
def api_get_preferences() -> JSONResponse:
    return JSONResponse(_serialize_preferences(), headers={"Cache-Control": "no-store"})


@app.post("/api/preferences")
def api_save_preferences(
    score_effort: str | None = Form(default=None),
    tailor_effort: str | None = Form(default=None),
    profile_dir: str | None = Form(default=None),
    pdf_output_dir: str | None = Form(default=None),
) -> JSONResponse:
    current = load_effort_preferences(settings)
    next_score = current.score_effort if score_effort is None else score_effort
    next_tailor = current.tailor_effort if tailor_effort is None else tailor_effort

    if profile_dir is not None and profile_dir.strip():
        candidate_profile = Path(profile_dir.strip()).expanduser()
        missing = validate_profile_dir(candidate_profile)
        if missing:
            return JSONResponse(
                {
                    "error": (
                        "A pasta do currículo base selecionada não contém os arquivos esperados: "
                        + ", ".join(missing)
                    ),
                    "missing": missing,
                },
                status_code=400,
                headers={"Cache-Control": "no-store"},
            )

    try:
        save_effort_preferences(
            next_score,
            next_tailor,
            settings,
            profile_dir=profile_dir,
            pdf_output_dir=pdf_output_dir,
        )
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400, headers={"Cache-Control": "no-store"})

    return JSONResponse(_serialize_preferences(), headers={"Cache-Control": "no-store"})


@app.post("/api/pick-folder")
def api_pick_folder(
    initial_dir: str = Form(default=""),
    title: str = Form(default="Escolher pasta"),
) -> JSONResponse:
    try:
        selected, cancelled = _pick_folder_native(initial_dir=initial_dir, title=title)
    except RuntimeError as exc:
        return JSONResponse({"error": str(exc)}, status_code=501, headers={"Cache-Control": "no-store"})
    return JSONResponse(
        {"path": selected, "cancelled": cancelled},
        headers={"Cache-Control": "no-store"},
    )


@app.post("/api/analyze")
def api_analyze(
    empresa: str = Form(default=""),
    vaga_texto: str = Form(default=""),
    submission_id: str = Form(default=""),
) -> JSONResponse:
    """Enfileira uma nova vaga via AJAX sem recarregar a página."""
    dup_url = _get_duplicate_redirect(submission_id)
    if dup_url:
        existing_id = dup_url.rsplit("/", 1)[-1]
        match = next((r for r in list_runs(settings) if r.run_id == existing_id), None)
        if match is not None:
            return JSONResponse(
                {
                    "run": _serialize_summary(match),
                    "next_submission_id": uuid.uuid4().hex,
                    "duplicate": True,
                }
            )

    cleaned = sanitize_job_text(vaga_texto)
    if len(cleaned) < MIN_JOB_CHARS:
        return JSONResponse(
            {
                "error": f"A descrição da vaga precisa ter pelo menos {MIN_JOB_CHARS} caracteres (atual: {len(cleaned)})."
            },
            status_code=400,
        )

    run_id = create_pending_run(cleaned, settings, empresa=empresa)
    job_queue.enqueue_analysis(run_id, settings, ai_runner=run_structured)
    _remember_redirect(submission_id, f"/runs/{run_id}")

    created = next(r for r in list_runs(settings) if r.run_id == run_id)
    return JSONResponse(
        {
            "run": _serialize_summary(created),
            "next_submission_id": uuid.uuid4().hex,
        },
        status_code=201,
        headers={"Cache-Control": "no-store"},
    )


@app.get("/runs/{run_id}", response_class=HTMLResponse)
def view_run(
    request: Request,
    run_id: str,
    tab: str = "score",
    queued: int = 0,
    busy_msg: int = 0,
) -> HTMLResponse:
    try:
        run = load_run(run_id, settings)
    except (FileNotFoundError, ValueError):
        return _render_page(
            request,
            error="Esta análise não foi encontrada (pode ter sido excluída).",
            status_code=404,
        )

    valid_tabs = {"score", "gaps", "curriculo", "cover", "vaga"}
    active_tab = tab if tab in valid_tabs else "score"

    notice = None
    if queued > 1:
        notice = f"{queued} vagas enviadas para a fila! Você pode navegar livremente entre elas na barra lateral enquanto o agy processa."
    elif busy_msg:
        notice = "Esta vaga já está sendo processada pelo agy. Aguarde finalizar para alterar ou excluir."

    return _render_page(request, selected=run, active_tab=active_tab, notice=notice)


@app.post("/analyze", response_model=None)
def analyze_job(
    request: Request,
    empresa: str = Form(default=""),
    vaga_texto: str = Form(default=""),
    submission_id: str = Form(default=""),
) -> Response:
    dup_url = _get_duplicate_redirect(submission_id)
    if dup_url:
        return RedirectResponse(url=dup_url, status_code=303)

    cleaned = sanitize_job_text(vaga_texto)
    if len(cleaned) < MIN_JOB_CHARS:
        return _render_page(
            request,
            empresa_draft=empresa,
            vaga_draft=vaga_texto,
            error=f"A descrição da vaga precisa ter pelo menos {MIN_JOB_CHARS} caracteres (atual: {len(cleaned)}).",
            status_code=400,
        )

    run_id = create_pending_run(cleaned, settings, empresa=empresa)
    job_queue.enqueue_analysis(run_id, settings, ai_runner=run_structured)
    redirect_url = "/?queued=1"
    _remember_redirect(submission_id, redirect_url)
    return RedirectResponse(url=redirect_url, status_code=303)


@app.post("/runs/{run_id}/retry", response_model=None)
def retry_analysis(
    request: Request,
    run_id: str,
    submission_id: str = Form(default=""),
) -> Response:
    dup_url = _get_duplicate_redirect(submission_id)
    if dup_url:
        return RedirectResponse(url=dup_url, status_code=303)

    try:
        run = load_run(run_id, settings)
    except (FileNotFoundError, ValueError):
        return _render_page(
            request,
            error="Esta análise não foi encontrada (pode ter sido excluída).",
            status_code=404,
        )

    if _is_run_busy(run):
        return RedirectResponse(url=f"/runs/{run_id}?busy_msg=1", status_code=303)

    job_queue.enqueue_analysis(run_id, settings, ai_runner=run_structured)
    redirect_url = f"/runs/{run_id}"
    _remember_redirect(submission_id, redirect_url)
    return RedirectResponse(url=redirect_url, status_code=303)


@app.post("/runs/{run_id}/generate", response_model=None)
def generate_resume(
    request: Request,
    run_id: str,
    submission_id: str = Form(default=""),
) -> Response:
    dup_url = _get_duplicate_redirect(submission_id)
    if dup_url:
        return RedirectResponse(url=dup_url, status_code=303)

    try:
        run = load_run(run_id, settings)
    except (FileNotFoundError, ValueError):
        return _render_page(
            request,
            error="Esta análise não foi encontrada (pode ter sido excluída).",
            status_code=404,
        )

    if _is_run_busy(run):
        return _render_page(
            request,
            selected=run,
            active_tab="curriculo",
            error="Esta vaga já está sendo processada pelo agy. Aguarde concluir antes de iniciar outra ação.",
            status_code=409,
        )

    if run.analise is None:
        return _render_page(
            request,
            selected=run,
            error="A análise da vaga precisa ser concluída antes de gerar o currículo.",
            status_code=409,
        )

    if not job_queue.enqueue_tailor(run_id, settings, ai_runner=run_structured):
        return RedirectResponse(url=f"/runs/{run_id}?tab=curriculo&busy_msg=1", status_code=303)

    redirect_url = f"/runs/{run_id}?tab=curriculo"
    _remember_redirect(submission_id, redirect_url)
    return RedirectResponse(url=redirect_url, status_code=303)


@app.post("/runs/{run_id}/update-job", response_model=None)
def update_job(
    request: Request,
    run_id: str,
    vaga_texto: str = Form(default=""),
    acao: str = Form(default="regenerate"),
    submission_id: str = Form(default=""),
) -> Response:
    dup_url = _get_duplicate_redirect(submission_id)
    if dup_url:
        return RedirectResponse(url=dup_url, status_code=303)

    try:
        run = load_run(run_id, settings)
    except (FileNotFoundError, ValueError):
        return _render_page(
            request,
            error="Esta análise não foi encontrada (pode ter sido excluída).",
            status_code=404,
        )

    if _is_run_busy(run):
        return _render_page(
            request,
            selected=run,
            active_tab="vaga",
            error="Não é possível editar esta vaga enquanto o agy ainda está processando.",
            status_code=409,
        )

    cleaned = sanitize_job_text(vaga_texto)
    if len(cleaned) < MIN_JOB_CHARS:
        return _render_page(
            request,
            selected=run,
            active_tab="vaga",
            edit_vaga_texto=vaga_texto,
            error=f"A descrição editada precisa ter pelo menos {MIN_JOB_CHARS} caracteres (atual: {len(cleaned)}).",
            status_code=400,
        )

    update_job_text(run_id, cleaned, settings)

    if acao == "reanalyze" or run.analise is None:
        job_queue.enqueue_analysis(run_id, settings, ai_runner=run_structured)
        redirect_url = f"/runs/{run_id}?tab=score"
    else:
        job_queue.enqueue_tailor(run_id, settings, ai_runner=run_structured)
        redirect_url = f"/runs/{run_id}?tab=curriculo"

    _remember_redirect(submission_id, redirect_url)
    return RedirectResponse(url=redirect_url, status_code=303)


@app.get("/runs/{run_id}/preview", response_class=HTMLResponse)
def preview_resume(run_id: str) -> HTMLResponse:
    try:
        run = load_run(run_id, settings)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    if run.status == "generating":
        raise HTTPException(status_code=409, detail="Currículo sendo gerado no momento.")

    html_path = run.folder / "curriculo.html"
    if not html_path.exists():
        raise HTTPException(status_code=404, detail="Currículo ainda não foi gerado.")
    return HTMLResponse(
        html_path.read_text(encoding="utf-8"),
        headers={"Cache-Control": "no-store"},
    )


@app.get("/runs/{run_id}/pdf")
def download_pdf(run_id: str) -> FileResponse:
    try:
        run = load_run(run_id, settings)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    if run.status == "generating":
        raise HTTPException(status_code=409, detail="Currículo sendo gerado no momento.")

    pdf_path = run.folder / "curriculo.pdf"
    if not pdf_path.exists() or run.analise is None:
        raise HTTPException(status_code=404, detail="PDF ainda não foi gerado.")

    filename = resume_pdf_filename(run.analise, settings.contact.nome)
    return FileResponse(
        pdf_path,
        media_type="application/pdf",
        filename=filename,
        headers={"Cache-Control": "no-store"},
    )


@app.get("/runs/{run_id}/cover-letter")
def download_cover_letter(run_id: str) -> FileResponse:
    try:
        run = load_run(run_id, settings)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    if run.status == "generating":
        raise HTTPException(status_code=409, detail="Cover letter sendo gerada no momento.")

    letter_path = run.folder / "cover-letter.txt"
    if not letter_path.exists() or run.analise is None:
        raise HTTPException(status_code=404, detail="Cover letter ainda não foi gerada.")

    prefix = safe_filename(settings.contact.nome) if settings.contact.nome.strip() else "Candidato"
    empresa_slug = safe_filename(run.analise.empresa)
    lang_tag = "EN" if run.analise.idioma_vaga == "en" else "PT-BR"
    filename = f"{prefix}-Cover-Letter-{empresa_slug}-{lang_tag}.txt"
    return FileResponse(
        letter_path,
        media_type="text/plain; charset=utf-8",
        filename=filename,
        headers={"Cache-Control": "no-store"},
    )


@app.get("/runs/{run_id}/cover-letter/pdf")
def download_cover_letter_pdf(run_id: str) -> FileResponse:
    try:
        run = load_run(run_id, settings)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    if run.status == "generating":
        raise HTTPException(status_code=409, detail="Cover letter sendo gerada no momento.")

    if run.analise is None or run.curriculo is None or not run.curriculo.cover_letter.strip():
        raise HTTPException(status_code=404, detail="Cover letter ainda não foi gerada.")

    pdf_path = run.folder / "cover-letter.pdf"
    if not pdf_path.exists():
        build_cover_letter_files(run.curriculo, run.analise, run.folder, settings)

    filename = cover_letter_pdf_filename(run.analise, settings.contact.nome)
    return FileResponse(
        pdf_path,
        media_type="application/pdf",
        filename=filename,
        headers={"Cache-Control": "no-store"},
    )


@app.post("/runs/{run_id}/cover-letter/pdf")
def generate_cover_letter_pdf(
    run_id: str,
    cover_letter: str = Form(default=""),
) -> FileResponse:
    """Salva eventuais ajustes feitos no texto da Cover Letter, gera o PDF A4 e devolve para download."""
    try:
        run = load_run(run_id, settings)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    if _is_run_busy(run):
        raise HTTPException(status_code=409, detail="Aguarde o processamento atual terminar.")

    if run.analise is None or run.curriculo is None:
        raise HTTPException(status_code=404, detail="Cover letter ainda não foi gerada.")

    cleaned_text = cover_letter.replace("\r\n", "\n").strip()
    if not cleaned_text:
        cleaned_text = run.curriculo.cover_letter.strip()
    if not cleaned_text:
        raise HTTPException(status_code=400, detail="Texto da cover letter está vazio.")

    updated_cv = update_cover_letter(run_id, cleaned_text, settings)
    _, pdf_path, _ = build_cover_letter_files(updated_cv, run.analise, run.folder, settings)

    filename = cover_letter_pdf_filename(run.analise, settings.contact.nome)
    exported = export_pdf_to_user_dir(pdf_path, filename, settings)
    set_exported_cover_pdf(run_id, exported, settings)

    headers = {"Cache-Control": "no-store"}
    if exported is not None:
        headers["X-Exported-Path"] = str(exported)

    return FileResponse(
        pdf_path,
        media_type="application/pdf",
        filename=filename,
        headers=headers,
    )


@app.post("/runs/{run_id}/delete", response_model=None)
def remove_run(request: Request, run_id: str) -> Response:
    try:
        run = load_run(run_id, settings)
    except FileNotFoundError:
        return RedirectResponse(url="/", status_code=303)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if _is_run_busy(run):
        return _render_page(
            request,
            selected=run,
            error="Não é possível excluir esta vaga enquanto o agy ainda está processando.",
            status_code=409,
        )

    delete_run(run_id, settings)
    return RedirectResponse(url="/", status_code=303)
