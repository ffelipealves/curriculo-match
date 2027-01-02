from __future__ import annotations

import threading
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any, Callable

from src.ai import AIError, run_structured
from src.config import Settings, get_settings, load_effort_preferences
from src.pdf import (
    build_cover_letter_files,
    build_resume_files,
    cover_letter_pdf_filename,
    export_pdf_to_user_dir,
    resume_pdf_filename,
)
from src.profile import load_profile_text
from src.prompts import build_score_prompt, build_tailor_prompt
from src.schemas import AnaliseVaga, CurriculoAdaptado
from src.storage import (
    BUSY_STATUSES,
    list_runs,
    load_run,
    save_resume_data,
    set_run_status,
    update_analysis,
)

AIRunner = Callable[..., Any]


class JobQueue:
    """
    Fila simples em memória (ThreadPoolExecutor) para processar várias vagas
    em segundo plano sem travar o navegador nem sobrecarregar o `agy`.
    """

    def __init__(self, max_workers: int = 2) -> None:
        self._executor = ThreadPoolExecutor(
            max_workers=max_workers, thread_name_prefix="curriculo-worker"
        )
        self._lock = threading.Lock()
        self._active_runs: set[str] = set()
        self._futures: dict[str, Future[None]] = {}

    def is_busy(self, run_id: str) -> bool:
        with self._lock:
            return run_id in self._active_runs

    def active_count(self) -> int:
        with self._lock:
            return len(self._active_runs)

    def recover_orphaned_runs(self, settings: Settings) -> None:
        """Se o servidor reiniciar no meio de um job, marca órfãos como erro para não travar girando."""
        for item in list_runs(settings):
            if item.status in BUSY_STATUSES and not self.is_busy(item.run_id):
                set_run_status(
                    item.run_id,
                    "error",
                    settings,
                    progress_percent=0,
                    progress_message="Interrompido",
                    error_message="Processamento interrompido porque o servidor foi reiniciado. Clique em 'Tentar novamente'.",
                )

    def enqueue_analysis(
        self,
        run_id: str,
        settings: Settings,
        *,
        ai_runner: AIRunner = run_structured,
    ) -> bool:
        """Coloca a análise de score da vaga na fila. Retorna False se já estiver em processamento."""
        with self._lock:
            if run_id in self._active_runs:
                return False
            self._active_runs.add(run_id)

        set_run_status(
            run_id,
            "queued",
            settings,
            progress_percent=5,
            progress_message="Na fila aguardando vaga disponível...",
            reset_timer=True,
        )
        future = self._executor.submit(self._run_analysis, run_id, settings, ai_runner)
        with self._lock:
            self._futures[run_id] = future
        return True

    def enqueue_tailor(
        self,
        run_id: str,
        settings: Settings,
        *,
        ai_runner: AIRunner = run_structured,
    ) -> bool:
        """Coloca a geração de currículo/PDF na fila. Retorna False se já estiver em processamento."""
        with self._lock:
            if run_id in self._active_runs:
                return False
            self._active_runs.add(run_id)

        set_run_status(
            run_id,
            "queued",
            settings,
            progress_percent=5,
            progress_message="Na fila para gerar currículo...",
            reset_timer=True,
        )
        future = self._executor.submit(self._run_tailor, run_id, settings, ai_runner)
        with self._lock:
            self._futures[run_id] = future
        return True

    def wait_idle(self, timeout: float = 15.0) -> None:
        """Aguarda todos os jobs atuais terminarem (útil em testes automatizados)."""
        with self._lock:
            pending = list(self._futures.values())
        for fut in pending:
            fut.result(timeout=timeout)

    def _release(self, run_id: str) -> None:
        with self._lock:
            self._active_runs.discard(run_id)
            self._futures.pop(run_id, None)

    def _run_analysis(
        self, run_id: str, settings: Settings, ai_runner: AIRunner
    ) -> None:
        try:
            set_run_status(
                run_id,
                "analyzing",
                settings,
                progress_percent=12,
                progress_message="Lendo seu perfil base e preparando prompt...",
            )
            run = load_run(run_id, settings)
            perfil_texto = load_profile_text(settings)
            prompt = build_score_prompt(
                perfil_texto,
                run.vaga_texto,
                empresa_informada=run.empresa_informada,
            )

            def on_progress(msg: str, pct: int) -> None:
                set_run_status(
                    run_id,
                    "analyzing",
                    settings,
                    progress_percent=pct,
                    progress_message=msg,
                )

            prefs = load_effort_preferences(settings)
            analise = ai_runner(
                prompt,
                AnaliseVaga,
                settings,
                effort=prefs.score_effort,
                on_progress=on_progress,
            )
            if run.empresa_informada:
                analise = analise.model_copy(update={"empresa": run.empresa_informada})
            set_run_status(
                run_id,
                "analyzing",
                settings,
                progress_percent=95,
                progress_message="Salvando análise...",
            )
            update_analysis(run_id, analise, settings)
        except (FileNotFoundError, AIError, RuntimeError, Exception) as exc:
            set_run_status(
                run_id,
                "error",
                settings,
                progress_percent=0,
                progress_message="Erro na análise",
                error_message=str(exc),
            )
        finally:
            self._release(run_id)

    def _run_tailor(
        self, run_id: str, settings: Settings, ai_runner: AIRunner
    ) -> None:
        try:
            set_run_status(
                run_id,
                "generating",
                settings,
                progress_percent=12,
                progress_message="Preparando adaptação do currículo...",
            )
            run = load_run(run_id, settings)
            if run.analise is None:
                raise RuntimeError("A análise da vaga precisa concluir antes de gerar o currículo.")

            perfil_texto = load_profile_text(settings)
            prompt = build_tailor_prompt(
                perfil_texto,
                run.vaga_texto,
                run.analise,
                candidate_name=settings.contact.nome,
            )

            def on_progress(msg: str, pct: int) -> None:
                scaled = min(82, max(15, int(pct * 0.9)))
                set_run_status(
                    run_id,
                    "generating",
                    settings,
                    progress_percent=scaled,
                    progress_message=msg,
                )

            prefs = load_effort_preferences(settings)
            curriculo = ai_runner(
                prompt,
                CurriculoAdaptado,
                settings,
                effort=prefs.tailor_effort,
                on_progress=on_progress,
            )
            set_run_status(
                run_id,
                "generating",
                settings,
                progress_percent=88,
                progress_message="Renderizando HTML e exportando PDFs (currículo e cover letter)...",
            )
            _, pdf_path, pdf_pages = build_resume_files(curriculo, run.folder, settings)
            exported_pdf = export_pdf_to_user_dir(
                pdf_path,
                resume_pdf_filename(run.analise, settings.contact.nome),
                settings,
            )
            exported_cover_pdf = None
            if curriculo.cover_letter.strip():
                _, cover_pdf_path, _ = build_cover_letter_files(
                    curriculo, run.analise, run.folder, settings
                )
                exported_cover_pdf = export_pdf_to_user_dir(
                    cover_pdf_path,
                    cover_letter_pdf_filename(run.analise, settings.contact.nome),
                    settings,
                )
            save_resume_data(
                run_id,
                curriculo,
                pdf_pages,
                settings,
                exported_pdf_path=exported_pdf,
                exported_cover_pdf_path=exported_cover_pdf,
            )
        except (FileNotFoundError, AIError, RuntimeError, Exception) as exc:
            set_run_status(
                run_id,
                "error",
                settings,
                progress_percent=0,
                progress_message="Erro ao gerar currículo",
                error_message=str(exc),
            )
        finally:
            self._release(run_id)


job_queue = JobQueue(max_workers=get_settings().job_max_workers)
