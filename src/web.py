from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import (
    FileResponse,
    HTMLResponse,
    JSONResponse,
    RedirectResponse,
    Response,
    StreamingResponse,
)
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from src.ai import AIError, fetch_usage, run_structured
from src.events import event_hub
from src.export import build_applications_csv, build_applications_xlsx, export_filename
from src.config import (
    API_PROVIDERS,
    DEFAULT_OPENAI_BASE_URL,
    PROVIDER_CATALOG,
    VALID_PROVIDERS,
    format_model_hint,
    get_cli_availability,
    get_settings,
    load_effort_preferences,
    mask_api_key,
    resolve_active_ai_config,
    resolve_api_key,
    resolve_profile_dir,
    resolve_provider_model,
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
    get_run_summary,
    list_runs,
    load_run,
    set_exported_cover_pdf,
    update_application_tracking,
    update_cover_letter,
    update_job_text,
)


class ApplicationUpdatePayload(BaseModel):
    application_status: str | None = None
    application_url: str | None = None
    application_notes: str | None = None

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
    effective_profile = resolve_profile_dir(settings, prefs=prefs)
    missing = validate_profile_dir(effective_profile)
    profile_valid = len(missing) == 0
    pdf_output_dir = prefs.pdf_output_dir

    score_cfg = resolve_active_ai_config(settings, effort=prefs.score_effort, prefs=prefs)
    tailor_cfg = resolve_active_ai_config(settings, effort=prefs.tailor_effort, prefs=prefs)
    cli_avail = get_cli_availability(settings)

    api_keys: dict[str, dict] = {}
    for pid in ("gemini_api", "openai_api", "anthropic_api"):
        raw_key, source = resolve_api_key(pid, settings, prefs)
        api_keys[pid] = {
            "configured": bool(raw_key),
            "source": source,
            "hint": mask_api_key(raw_key),
        }

    models = {
        "agy_model": resolve_provider_model("agy", settings, prefs),
        "codex_model": prefs.codex_model or settings.codex_model,
        "claude_model": prefs.claude_model or settings.claude_model,
        "gemini_api_model": resolve_provider_model("gemini_api", settings, prefs),
        "openai_api_model": resolve_provider_model("openai_api", settings, prefs),
        "anthropic_api_model": resolve_provider_model("anthropic_api", settings, prefs),
    }
    effective_openai_base_url = (
        prefs.openai_base_url or settings.openai_base_url or DEFAULT_OPENAI_BASE_URL
    )

    providers: list[dict] = []
    for pid in VALID_PROVIDERS:
        meta = dict(PROVIDER_CATALOG[pid])
        meta["model"] = models[f"{pid}_model"]
        if meta["kind"] == "cli":
            meta["installed"] = cli_avail.get(pid, False)
            meta["ready"] = meta["installed"]
        else:
            key_info = api_keys[pid]
            meta["api_key_configured"] = key_info["configured"]
            meta["api_key_source"] = key_info["source"]
            meta["api_key_hint"] = key_info["hint"]
            is_custom_openai = (
                pid == "openai_api"
                and not effective_openai_base_url.startswith("https://api.openai.com")
            )
            meta["ready"] = key_info["configured"] or is_custom_openai
        providers.append(meta)

    active_meta = PROVIDER_CATALOG[score_cfg.provider]

    return {
        "ai_provider": score_cfg.provider,
        "ai_provider_label": score_cfg.provider_label,
        "ai_provider_short": score_cfg.short_label,
        "ai_provider_kind": score_cfg.kind,
        "supports_usage": bool(active_meta["supports_usage"]),
        "supports_effort": bool(active_meta["supports_effort"]),
        "score_effort": prefs.score_effort,
        "tailor_effort": prefs.tailor_effort,
        "score_model": format_model_hint(score_cfg),
        "tailor_model": format_model_hint(tailor_cfg),
        "models": models,
        "openai_base_url": effective_openai_base_url,
        "cli_availability": cli_avail,
        "api_keys": api_keys,
        "providers": providers,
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
        "created_at": r.created_at,
        "updated_at": r.updated_at,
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
        "application_status": r.application_status,
        "applied_at": r.applied_at,
        "application_updated_at": r.application_updated_at,
        "application_url": r.application_url,
        "application_notes": r.application_notes,
    }


def _serialize_run_detail(run: RunRecord) -> dict:
    ats_coverage = (
        compute_ats_coverage(run.analise.palavras_chave_vaga, run.curriculo)
        if run.analise and run.has_resume
        else None
    )
    busy = _is_run_busy(run)
    return {
        "run_id": run.run_id,
        "created_at": run.created_at,
        "updated_at": run.updated_at,
        "status": run.status,
        "is_busy": busy,
        "is_initial_loading": busy and run.analise is None,
        "has_analysis": run.analise is not None,
        "has_resume": run.has_resume,
        "progress_percent": run.progress_percent,
        "progress_message": run.progress_message,
        "started_at": run.started_at,
        "error_message": run.error_message,
        "label": run.label,
        "empresa_informada": run.empresa_informada,
        "vaga_texto": run.vaga_texto,
        "analise": run.analise.model_dump() if run.analise else None,
        "curriculo": run.curriculo.model_dump() if run.curriculo else None,
        "ats_coverage": ats_coverage,
        "pdf_pages": run.pdf_pages,
        "exported_pdf_path": run.exported_pdf_path,
        "exported_cover_pdf_path": run.exported_cover_pdf_path,
        "application_status": run.application_status,
        "applied_at": run.applied_at,
        "application_updated_at": run.application_updated_at,
        "application_url": run.application_url,
        "application_notes": run.application_notes,
    }


def _build_status_payload() -> dict:
    runs = list_runs(settings)
    return {
        "now": time.time(),
        "has_busy": any(r.is_busy for r in runs),
        "min_job_chars": MIN_JOB_CHARS,
        "runs": [_serialize_summary(r) for r in runs],
    }


def _spa_index_path() -> Path | None:
    candidate = settings.project_dir / "frontend" / "dist" / "index.html"
    return candidate if candidate.is_file() else None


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
            "ai_provider": pref_data["ai_provider"],
            "ai_provider_label": pref_data["ai_provider_label"],
            "ai_provider_short": pref_data["ai_provider_short"],
            "ai_provider_kind": pref_data["ai_provider_kind"],
            "supports_usage": pref_data["supports_usage"],
            "supports_effort": pref_data["supports_effort"],
            "providers_meta": pref_data["providers"],
            "provider_models": pref_data["models"],
            "openai_base_url": pref_data["openai_base_url"],
            "api_keys_meta": pref_data["api_keys"],
            "cli_availability": pref_data["cli_availability"],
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


@app.get("/assets/{asset_path:path}", include_in_schema=False)
def frontend_assets(asset_path: str) -> FileResponse:
    assets_root = (settings.project_dir / "frontend" / "dist" / "assets").resolve()
    target = (assets_root / asset_path).resolve()
    if not str(target).startswith(str(assets_root)) or not target.is_file():
        raise HTTPException(status_code=404, detail="Asset não encontrado.")
    return FileResponse(target, headers={"Cache-Control": "public, max-age=31536000, immutable"})


@app.get("/candidaturas", response_model=None)
def applications_page(request: Request) -> Response:
    spa_index = _spa_index_path()
    if spa_index is not None:
        return FileResponse(spa_index, headers={"Cache-Control": "no-store"})
    return RedirectResponse(url="/", status_code=303)


@app.get("/", response_model=None)
def home(request: Request, queued: int = 0, legacy: int = 0) -> Response:
    if not legacy:
        spa_index = _spa_index_path()
        if spa_index is not None:
            return FileResponse(spa_index, headers={"Cache-Control": "no-store"})
    notice = None
    if queued == 1:
        notice = "1 vaga adicionada à fila! Você já pode colar outra abaixo ou acompanhar na barra lateral."
    elif queued > 1:
        notice = f"{queued} vagas adicionadas à fila! Navegue entre elas na barra lateral enquanto processam."
    return _render_page(request, notice=notice)


@app.get("/api/status")
def api_status() -> JSONResponse:
    """Endpoint leve com o snapshot atual de todas as vagas."""
    return JSONResponse(
        _build_status_payload(),
        headers={"Cache-Control": "no-store"},
    )


@app.get("/api/runs")
def api_list_runs() -> JSONResponse:
    """Lista todas as vagas (alias semântico de /api/status para o frontend SPA)."""
    return JSONResponse(
        _build_status_payload(),
        headers={"Cache-Control": "no-store"},
    )


@app.get("/api/events")
async def api_events(request: Request, once: int = 0) -> StreamingResponse:
    """
    Stream Server-Sent Events (SSE) empurrando atualizações em tempo real
    sempre que qualquer vaga muda de status, progresso ou é criada/excluída.
    """

    async def event_stream():
        if once:
            initial = json.dumps(
                await asyncio.to_thread(_build_status_payload), ensure_ascii=False
            )
            yield f"event: status\ndata: {initial}\n\n"
            return

        # Assina ANTES de ler o snapshot inicial para nunca perder eventos publicados nesse intervalo
        loop = asyncio.get_running_loop()
        token = event_hub.subscribe(loop)
        _, queue = token
        try:
            yield "retry: 2000\n\n"
            sent_version = event_hub.version
            initial = json.dumps(
                await asyncio.to_thread(_build_status_payload), ensure_ascii=False
            )
            yield f"event: status\ndata: {initial}\n\n"

            while True:
                if await request.is_disconnected():
                    break
                # Se houve publish enquanto serializávamos o snapshot anterior, emite imediatamente
                if event_hub.version > sent_version:
                    while not queue.empty():
                        try:
                            queue.get_nowait()
                        except asyncio.QueueEmpty:
                            break
                    sent_version = event_hub.version
                    payload = json.dumps(
                        await asyncio.to_thread(_build_status_payload), ensure_ascii=False
                    )
                    yield f"event: status\ndata: {payload}\n\n"
                    continue

                try:
                    await asyncio.wait_for(queue.get(), timeout=15.0)
                    sent_version = event_hub.version
                    payload = json.dumps(
                        await asyncio.to_thread(_build_status_payload), ensure_ascii=False
                    )
                    yield f"event: status\ndata: {payload}\n\n"
                except asyncio.TimeoutError:
                    yield "event: ping\ndata: {}\n\n"
        except asyncio.CancelledError:
            pass
        finally:
            event_hub.unsubscribe(token)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/api/runs/{run_id}")
def api_get_run(run_id: str) -> JSONResponse:
    """Retorna todos os detalhes de uma análise (score, currículo, cover letter, ATS)."""
    try:
        run = load_run(run_id, settings)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=404, detail="Esta análise não foi encontrada.") from exc
    return JSONResponse(
        {"now": time.time(), "run": _serialize_run_detail(run)},
        headers={"Cache-Control": "no-store"},
    )


@app.post("/api/runs/{run_id}/generate")
def api_generate_resume(
    run_id: str,
    submission_id: str = Form(default=""),
) -> JSONResponse:
    """Enfileira geração/regeração de currículo + cover letter via JSON API."""
    try:
        run = load_run(run_id, settings)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=404, detail="Esta análise não foi encontrada.") from exc

    if _is_run_busy(run):
        return JSONResponse(
            {"error": "Esta vaga já está sendo processada pela IA. Aguarde concluir."},
            status_code=409,
        )

    if run.analise is None:
        return JSONResponse(
            {"error": "A análise da vaga precisa ser concluída antes de gerar o currículo."},
            status_code=409,
        )

    if not job_queue.enqueue_tailor(run_id, settings, ai_runner=run_structured):
        return JSONResponse(
            {"error": "Esta vaga já está sendo processada pela IA."},
            status_code=409,
        )

    updated = load_run(run_id, settings)
    return JSONResponse(
        {"run": _serialize_run_detail(updated)},
        status_code=202,
        headers={"Cache-Control": "no-store"},
    )


@app.post("/api/runs/{run_id}/retry")
def api_retry_analysis(run_id: str) -> JSONResponse:
    """Reenfileira a análise de uma vaga após erro."""
    try:
        run = load_run(run_id, settings)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=404, detail="Esta análise não foi encontrada.") from exc

    if _is_run_busy(run):
        return JSONResponse(
            {"error": "Esta vaga já está sendo processada pela IA."},
            status_code=409,
        )

    job_queue.enqueue_analysis(run_id, settings, ai_runner=run_structured)
    updated = load_run(run_id, settings)
    return JSONResponse(
        {"run": _serialize_run_detail(updated)},
        status_code=202,
        headers={"Cache-Control": "no-store"},
    )


@app.post("/api/runs/{run_id}/update-job")
def api_update_job(
    run_id: str,
    vaga_texto: str = Form(default=""),
    acao: str = Form(default="regenerate"),
) -> JSONResponse:
    """Atualiza vaga.txt e reenfileira reanálise ou regeração do currículo."""
    try:
        run = load_run(run_id, settings)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=404, detail="Esta análise não foi encontrada.") from exc

    if _is_run_busy(run):
        return JSONResponse(
            {"error": "Não é possível editar esta vaga enquanto a IA ainda está processando."},
            status_code=409,
        )

    cleaned = sanitize_job_text(vaga_texto)
    if len(cleaned) < MIN_JOB_CHARS:
        return JSONResponse(
            {
                "error": f"A descrição editada precisa ter pelo menos {MIN_JOB_CHARS} caracteres (atual: {len(cleaned)})."
            },
            status_code=400,
        )

    update_job_text(run_id, cleaned, settings)
    if acao == "reanalyze" or run.analise is None:
        job_queue.enqueue_analysis(run_id, settings, ai_runner=run_structured)
        next_tab = "score"
    else:
        job_queue.enqueue_tailor(run_id, settings, ai_runner=run_structured)
        next_tab = "curriculo"

    updated = load_run(run_id, settings)
    return JSONResponse(
        {"run": _serialize_run_detail(updated), "next_tab": next_tab},
        status_code=202,
        headers={"Cache-Control": "no-store"},
    )


@app.delete("/api/runs/{run_id}")
def api_delete_run(run_id: str) -> JSONResponse:
    """Exclui uma análise salva via JSON API (bloqueado se is_busy)."""
    try:
        run = load_run(run_id, settings)
    except FileNotFoundError:
        return JSONResponse({"deleted": True, "run_id": run_id})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if _is_run_busy(run):
        return JSONResponse(
            {"error": "Não é possível excluir esta vaga enquanto a IA ainda está processando."},
            status_code=409,
        )

    delete_run(run_id, settings)
    return JSONResponse({"deleted": True, "run_id": run_id}, headers={"Cache-Control": "no-store"})


@app.patch("/api/runs/{run_id}/application")
def api_update_application(run_id: str, payload: ApplicationUpdatePayload) -> JSONResponse:
    """Atualiza tag do funil de candidaturas, link e anotações de uma vaga."""
    try:
        updated = update_application_tracking(
            run_id,
            settings,
            application_status=payload.application_status,
            application_url=payload.application_url,
            application_notes=payload.application_notes,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Esta análise não foi encontrada.") from exc
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400, headers={"Cache-Control": "no-store"})

    return JSONResponse(
        {"run": _serialize_run_detail(updated)},
        headers={"Cache-Control": "no-store"},
    )


@app.get("/api/applications/export")
def api_export_applications(
    status: str | None = None,
    q: str | None = None,
    min_score: int | None = None,
    format: str = "xlsx",
) -> Response:
    """Exporta as candidaturas filtradas em Excel (.xlsx) ou CSV (.csv)."""
    runs = list_runs(
        settings,
        application_status=status,
        query=q,
        min_score=min_score,
    )
    fmt = (format or "xlsx").strip().lower()
    filename = export_filename(fmt)
    if fmt == "csv":
        content = build_applications_csv(runs)
        media_type = "text/csv; charset=utf-8"
    else:
        content = build_applications_xlsx(runs)
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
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
    ai_provider: str | None = Form(default=None),
    agy_model: str | None = Form(default=None),
    codex_model: str | None = Form(default=None),
    claude_model: str | None = Form(default=None),
    gemini_api_model: str | None = Form(default=None),
    openai_api_model: str | None = Form(default=None),
    anthropic_api_model: str | None = Form(default=None),
    openai_base_url: str | None = Form(default=None),
    gemini_api_key: str | None = Form(default=None),
    openai_api_key: str | None = Form(default=None),
    anthropic_api_key: str | None = Form(default=None),
    clear_gemini_api_key: str | None = Form(default=None),
    clear_openai_api_key: str | None = Form(default=None),
    clear_anthropic_api_key: str | None = Form(default=None),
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

    def _is_truthy(val: str | None) -> bool:
        return (val or "").strip().lower() in ("1", "true", "yes", "on")

    clear_gemini = _is_truthy(clear_gemini_api_key)
    clear_openai = _is_truthy(clear_openai_api_key)
    clear_anthropic = _is_truthy(clear_anthropic_api_key)

    target_provider = (
        current.ai_provider if ai_provider is None else ai_provider.strip().lower()
    )
    if target_provider in API_PROVIDERS:
        # Verifica se o provider de API escolhido terá uma chave disponível (ou base_url local)
        effective_base_url = (
            (openai_base_url.strip().rstrip("/") if openai_base_url is not None else "")
            or current.openai_base_url
            or settings.openai_base_url
            or DEFAULT_OPENAI_BASE_URL
        )
        submitted_keys = {
            "gemini_api": (gemini_api_key or "").strip(),
            "openai_api": (openai_api_key or "").strip(),
            "anthropic_api": (anthropic_api_key or "").strip(),
        }
        cleared_flags = {
            "gemini_api": clear_gemini,
            "openai_api": clear_openai,
            "anthropic_api": clear_anthropic,
        }
        env_keys = {
            "gemini_api": settings.gemini_api_key,
            "openai_api": settings.openai_api_key,
            "anthropic_api": settings.anthropic_api_key,
        }
        saved_keys = {
            "gemini_api": current.gemini_api_key,
            "openai_api": current.openai_api_key,
            "anthropic_api": current.anthropic_api_key,
        }
        has_key = bool(
            submitted_keys[target_provider]
            or (not cleared_flags[target_provider] and saved_keys[target_provider])
            or env_keys[target_provider]
        )
        allow_keyless_openai = (
            target_provider == "openai_api"
            and not effective_base_url.startswith("https://api.openai.com")
        )
        if not has_key and not allow_keyless_openai:
            label = PROVIDER_CATALOG[target_provider]["label"]
            return JSONResponse(
                {
                    "error": (
                        f"Para usar {label}, informe sua chave de API abaixo (ou configure no arquivo .env)."
                    )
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
            ai_provider=ai_provider,
            agy_model=agy_model,
            codex_model=codex_model,
            claude_model=claude_model,
            gemini_api_model=gemini_api_model,
            openai_api_model=openai_api_model,
            anthropic_api_model=anthropic_api_model,
            openai_base_url=openai_base_url,
            gemini_api_key=gemini_api_key,
            openai_api_key=openai_api_key,
            anthropic_api_key=anthropic_api_key,
            clear_gemini_api_key=clear_gemini,
            clear_openai_api_key=clear_openai,
            clear_anthropic_api_key=clear_anthropic,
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
        match = get_run_summary(existing_id, settings)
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

    created = get_run_summary(run_id, settings)
    if created is None:
        created = next(r for r in list_runs(settings) if r.run_id == run_id)
    return JSONResponse(
        {
            "run": _serialize_summary(created),
            "next_submission_id": uuid.uuid4().hex,
        },
        status_code=201,
        headers={"Cache-Control": "no-store"},
    )


@app.get("/runs/{run_id}", response_model=None)
def view_run(
    request: Request,
    run_id: str,
    tab: str = "score",
    queued: int = 0,
    busy_msg: int = 0,
    legacy: int = 0,
) -> Response:
    if not legacy:
        spa_index = _spa_index_path()
        if spa_index is not None:
            return FileResponse(spa_index, headers={"Cache-Control": "no-store"})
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
        notice = f"{queued} vagas enviadas para a fila! Você pode navegar livremente entre elas na barra lateral enquanto a IA processa."
    elif busy_msg:
        notice = "Esta vaga já está sendo processada pela IA. Aguarde finalizar para alterar ou excluir."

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
            error="Esta vaga já está sendo processada pela IA. Aguarde concluir antes de iniciar outra ação.",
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
            error="Não é possível editar esta vaga enquanto a IA ainda está processando.",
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
            error="Não é possível excluir esta vaga enquanto a IA ainda está processando.",
            status_code=409,
        )

    delete_run(run_id, settings)
    return RedirectResponse(url="/", status_code=303)
