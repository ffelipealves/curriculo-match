import { useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  Check,
  ChevronDown,
  ChevronUp,
  Copy,
  Download,
  ExternalLink,
  FileText,
  Link2,
  Loader2,
  RotateCcw,
  Trash2,
} from 'lucide-react';
import {
  downloadCoverLetterPdf,
  generateResume,
  retryAnalysis,
  updateApplication,
  updateJobText,
} from '../api';
import {
  APPLICATION_STATUS_META,
  APPLICATION_STATUS_ORDER,
  type ApplicationStatus,
  type RunDetail,
  type TabId,
} from '../types';
import { AtsMeasureBar, CriterionMeasureCard, HeroMeasureTape } from './MeasureTape';
import {
  BTN_DANGER_CLASS,
  BTN_PRIMARY_CLASS,
  BTN_SECONDARY_CLASS,
  INPUT_CLASS,
  PANEL_CLASS,
  verdictMeta,
} from './ui';

interface RunDetailViewProps {
  run: RunDetail;
  serverClockOffsetMs: number;
  minJobChars: number;
  activeTab: TabId;
  foldersReady: boolean;
  onTabChange: (tab: TabId) => void;
  onRunUpdated: (run: RunDetail) => void;
  onRequestDelete: (run: RunDetail) => void;
  onRequireFolders: (action: () => void) => void;
  onToast: (message: string, isError?: boolean) => void;
}

function formatElapsed(seconds: number): string {
  const safe = Math.max(0, Math.floor(seconds));
  const mins = String(Math.floor(safe / 60)).padStart(2, '0');
  const secs = String(safe % 60).padStart(2, '0');
  return `${mins}:${secs}`;
}

function LiveProgressBox({
  message,
  percent,
  startedAt,
  serverClockOffsetMs,
  footnote,
}: {
  message: string;
  percent: number;
  startedAt: number | null;
  serverClockOffsetMs: number;
  footnote: string;
}) {
  const [elapsedSec, setElapsedSec] = useState(0);

  useEffect(() => {
    if (!startedAt) {
      setElapsedSec(0);
      return;
    }
    const tick = () => {
      const serverNowSec = (Date.now() + serverClockOffsetMs) / 1000;
      setElapsedSec(Math.max(0, serverNowSec - startedAt));
    };
    tick();
    const id = window.setInterval(tick, 1000);
    return () => window.clearInterval(id);
  }, [startedAt, serverClockOffsetMs]);

  return (
    <div
      aria-live="polite"
      className="mt-4 rounded-lg border border-indigo-border bg-indigo-soft/75 p-4"
    >
      <div className="mb-2 flex items-center justify-between gap-2 text-[0.86rem] font-bold text-ink">
        <span className="inline-flex items-center gap-2">
          <Loader2 className="h-4 w-4 shrink-0 animate-spin text-brand" aria-hidden="true" />
          <span>{message || 'Processando com a IA…'}</span>
        </span>
        <span className="font-measure text-indigo-ink">{percent}%</span>
      </div>
      <div className="measure-tape-mini">
        <div
          className="measure-tape-mini-fill measure-tape-mini-fill-high"
          style={{ width: `${Math.max(4, percent)}%` }}
        />
      </div>
      <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 text-[0.76rem] text-muted">
        <span>{footnote}</span>
        <span>
          Tempo decorrido:{' '}
          <strong className="font-measure text-ink">{formatElapsed(elapsedSec)}</strong>
        </span>
      </div>
    </div>
  );
}

export function RunDetailView({
  run,
  serverClockOffsetMs,
  minJobChars,
  activeTab,
  foldersReady,
  onTabChange,
  onRunUpdated,
  onRequestDelete,
  onRequireFolders,
  onToast,
}: RunDetailViewProps) {
  const [submitting, setSubmitting] = useState(false);
  const [exportingCoverPdf, setExportingCoverPdf] = useState(false);
  const [savingApp, setSavingApp] = useState(false);
  const [jobDraft, setJobDraft] = useState(run.vaga_texto);
  const [coverDraft, setCoverDraft] = useState(run.curriculo?.cover_letter ?? '');
  const [appUrlDraft, setAppUrlDraft] = useState(run.application_url || '');
  const [appNotesDraft, setAppNotesDraft] = useState(run.application_notes || '');
  const [notesOpen, setNotesOpen] = useState(
    Boolean(run.application_url || run.application_notes)
  );
  const savingMetaRef = useRef(false);
  const pendingMetaRef = useRef(false);
  const latestMetaRef = useRef({
    runId: run.run_id,
    savedUrl: run.application_url || '',
    savedNotes: run.application_notes || '',
    urlDraft: appUrlDraft,
    notesDraft: appNotesDraft,
  });
  latestMetaRef.current = {
    runId: run.run_id,
    savedUrl: run.application_url || '',
    savedNotes: run.application_notes || '',
    urlDraft: appUrlDraft,
    notesDraft: appNotesDraft,
  };

  useEffect(() => {
    setJobDraft(run.vaga_texto);
  }, [run.run_id, run.vaga_texto]);

  useEffect(() => {
    setCoverDraft(run.curriculo?.cover_letter ?? '');
  }, [run.run_id, run.curriculo?.cover_letter]);

  useEffect(() => {
    const activeId = document.activeElement?.id || '';
    if (activeId !== 'app-url-input') {
      setAppUrlDraft(run.application_url || '');
    }
    if (activeId !== 'app-notes-input') {
      setAppNotesDraft(run.application_notes || '');
    }
    if (run.application_url || run.application_notes) {
      setNotesOpen(true);
    }
  }, [run.run_id, run.application_url, run.application_notes]);

  async function handleApplicationStatusClick(nextStatus: ApplicationStatus) {
    if (savingApp || nextStatus === run.application_status) return;
    setSavingApp(true);
    try {
      const res = await updateApplication(run.run_id, { application_status: nextStatus });
      onRunUpdated(res.run);
      onToast(`Status atualizado: ${APPLICATION_STATUS_META[nextStatus].label}`);
    } catch (err) {
      onToast(err instanceof Error ? err.message : 'Erro ao atualizar status.', true);
    } finally {
      setSavingApp(false);
    }
  }

  async function handleSaveApplicationMeta() {
    if (savingMetaRef.current) {
      pendingMetaRef.current = true;
      return;
    }
    const { runId, savedUrl, savedNotes, urlDraft, notesDraft } = latestMetaRef.current;
    const trimmedUrl = urlDraft.trim();
    const trimmedNotes = notesDraft.trim();
    if (trimmedUrl === savedUrl.trim() && trimmedNotes === savedNotes.trim()) {
      return;
    }
    savingMetaRef.current = true;
    setSavingApp(true);
    try {
      const res = await updateApplication(runId, {
        application_url: trimmedUrl,
        application_notes: trimmedNotes,
      });
      latestMetaRef.current.savedUrl = res.run.application_url || '';
      latestMetaRef.current.savedNotes = res.run.application_notes || '';
      onRunUpdated(res.run);
      onToast('Link e anotações salvos.');
    } catch (err) {
      onToast(err instanceof Error ? err.message : 'Erro ao salvar anotações.', true);
    } finally {
      savingMetaRef.current = false;
      setSavingApp(false);
      if (pendingMetaRef.current) {
        pendingMetaRef.current = false;
        void handleSaveApplicationMeta();
      }
    }
  }

  const isJobDirty = jobDraft.trim() !== run.vaga_texto.trim();

  useEffect(() => {
    if (!isJobDirty) return;
    const handler = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = '';
    };
    window.addEventListener('beforeunload', handler);
    return () => window.removeEventListener('beforeunload', handler);
  }, [isJobDirty]);

  async function doGenerate() {
    if (submitting || run.is_busy) return;
    setSubmitting(true);
    try {
      const res = await generateResume(run.run_id);
      onRunUpdated(res.run);
      onTabChange('curriculo');
      onToast('Geração de currículo e cover letter iniciada.');
    } catch (err) {
      onToast(err instanceof Error ? err.message : 'Erro ao gerar currículo.', true);
    } finally {
      setSubmitting(false);
    }
  }

  function handleGenerateClick() {
    if (!foldersReady) {
      onRequireFolders(() => {
        void doGenerate();
      });
      return;
    }
    void doGenerate();
  }

  async function handleRetry() {
    if (submitting || run.is_busy) return;
    setSubmitting(true);
    try {
      const res = await retryAnalysis(run.run_id);
      onRunUpdated(res.run);
      onToast('Vaga reenviada para análise.');
    } catch (err) {
      onToast(err instanceof Error ? err.message : 'Erro ao tentar novamente.', true);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleUpdateJob(acao: 'regenerate' | 'reanalyze') {
    if (submitting || run.is_busy) return;
    const trimmed = jobDraft.trim();
    if (trimmed.length < minJobChars) {
      onToast(`A descrição precisa ter pelo menos ${minJobChars} caracteres.`, true);
      return;
    }
    setSubmitting(true);
    try {
      const res = await updateJobText(run.run_id, jobDraft, acao);
      onRunUpdated(res.run);
      onTabChange(res.next_tab);
      onToast(
        acao === 'reanalyze'
          ? 'Descrição atualizada — reanalisando score.'
          : 'Descrição atualizada — regerando currículo.'
      );
    } catch (err) {
      onToast(err instanceof Error ? err.message : 'Erro ao atualizar vaga.', true);
    } finally {
      setSubmitting(false);
    }
  }

  async function doDownloadCoverPdf() {
    if (exportingCoverPdf || run.is_busy) return;
    setExportingCoverPdf(true);
    try {
      const { exportedPath } = await downloadCoverLetterPdf(run.run_id, coverDraft);
      onToast(
        exportedPath
          ? `PDF da cover letter salvo em ${exportedPath}`
          : 'PDF da cover letter baixado!'
      );
    } catch (err) {
      onToast(err instanceof Error ? err.message : 'Erro ao gerar PDF da cover letter.', true);
    } finally {
      setExportingCoverPdf(false);
    }
  }

  function handleDownloadCoverPdfClick() {
    if (!foldersReady) {
      onRequireFolders(() => {
        void doDownloadCoverPdf();
      });
      return;
    }
    void doDownloadCoverPdf();
  }

  async function copyText(text: string, label: string) {
    try {
      await navigator.clipboard.writeText(text);
      onToast(`${label} copiado para a área de transferência!`);
    } catch {
      onToast('Não foi possível copiar automaticamente.', true);
    }
  }

  // --- Estado 1: ainda sem análise (analisando ou erro inicial) ---
  if (!run.analise) {
    return (
      <div className="flex flex-col gap-5">
        <section className={`${PANEL_CLASS} p-6`}>
          <div className="flex flex-col gap-2">
            <h1 className="text-balance text-[1.45rem] font-extrabold tracking-tight text-ink">
              {run.label}
            </h1>
            {run.empresa_informada ? (
              <div className="text-[0.95rem] font-semibold text-muted">
                {run.empresa_informada}
              </div>
            ) : null}
            <div className="mt-1 flex flex-wrap items-center gap-2">
              {run.is_busy ? (
                <span className="inline-flex items-center gap-1.5 rounded-full border border-indigo-border bg-indigo-soft px-2.5 py-0.5 text-[0.76rem] font-bold text-indigo-ink">
                  <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                  {run.status === 'queued' ? 'Na fila' : 'Analisando vaga…'}
                </span>
              ) : (
                <span className="inline-flex items-center rounded-full border border-danger-border bg-danger-soft px-2.5 py-0.5 text-[0.76rem] font-bold text-danger">
                  Erro na análise
                </span>
              )}
              {run.created_at ? (
                <span className="tabular text-[0.78rem] font-medium text-muted">
                  {run.created_at}
                </span>
              ) : null}
            </div>
          </div>

          {run.is_busy ? (
            <LiveProgressBox
              message={run.progress_message}
              percent={run.progress_percent}
              startedAt={run.started_at}
              serverClockOffsetMs={serverClockOffsetMs}
              footnote="Clique em Currículo Match no topo para enviar outra vaga enquanto esta termina."
            />
          ) : (
            <>
              {run.error_message ? (
                <div
                  role="alert"
                  className="mt-4 rounded-lg border border-danger-border bg-danger-soft px-4 py-3 text-[0.86rem] text-danger"
                >
                  <strong>Falha na análise:</strong> {run.error_message}
                </div>
              ) : null}
              <div className="mt-4 flex flex-wrap items-center gap-2.5">
                <button
                  type="button"
                  onClick={() => void handleRetry()}
                  disabled={submitting}
                  className={BTN_PRIMARY_CLASS}
                >
                  <RotateCcw className="h-4 w-4" aria-hidden="true" />
                  Tentar novamente
                </button>
                <button
                  type="button"
                  onClick={() => onRequestDelete(run)}
                  className={`ml-auto ${BTN_DANGER_CLASS}`}
                >
                  <Trash2 className="h-4 w-4" aria-hidden="true" />
                  Excluir
                </button>
              </div>
            </>
          )}
        </section>

        <section className={`${PANEL_CLASS} p-6`}>
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-[1.02rem] font-extrabold text-ink">Descrição da Vaga</h3>
            {run.is_busy ? (
              <span className="rounded-full border border-line bg-surface-tint px-2.5 py-0.5 text-[0.74rem] font-semibold text-muted">
                Edição bloqueada durante processamento
              </span>
            ) : null}
          </div>
          <textarea
            value={jobDraft}
            onChange={(e) => setJobDraft(e.target.value)}
            readOnly={run.is_busy}
            aria-label="Descrição da vaga"
            className={`${INPUT_CLASS} min-h-[240px] w-full resize-y p-4 text-[0.88rem] leading-relaxed read-only:opacity-75`}
          />
          {!run.is_busy ? (
            <div className="mt-3">
              <button
                type="button"
                onClick={() => void handleUpdateJob('reanalyze')}
                disabled={submitting}
                className={BTN_PRIMARY_CLASS}
              >
                Salvar e Analisar Novamente
              </button>
            </div>
          ) : null}
        </section>
      </div>
    );
  }

  // --- Estado 2: análise concluída ---
  const a = run.analise;
  const verdict = verdictMeta(a.veredito);

  const tabs: { id: TabId; label: string; pill?: string }[] = [
    { id: 'score', label: 'Score & Critérios', pill: String(a.criterios.length) },
    {
      id: 'gaps',
      label: 'Pontos Fortes & Gaps',
      pill: `${a.pontos_fortes.length}/${a.gaps.length}`,
    },
    {
      id: 'curriculo',
      label: 'Currículo & PDF',
      pill:
        run.status === 'generating'
          ? 'Gerando…'
          : run.has_resume
            ? 'Pronto'
            : undefined,
    },
    {
      id: 'cover',
      label: 'Cover Letter',
      pill:
        run.status === 'generating'
          ? 'Gerando…'
          : run.curriculo?.cover_letter
            ? 'Pronta'
            : undefined,
    },
    { id: 'vaga', label: 'Descrição da Vaga' },
  ];

  return (
    <div className="flex flex-col gap-5">
      {run.status === 'error' && run.error_message ? (
        <div
          role="alert"
          className="rounded-lg border border-danger-border bg-danger-soft px-4 py-3 text-[0.86rem] text-danger"
        >
          <strong>Falha no último processamento:</strong> {run.error_message}
        </div>
      ) : null}

      {/* Cabeçalho da Vaga + Fita Métrica Sob Medida */}
      <section className={`${PANEL_CLASS} p-5 sm:p-7`}>
        <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-3">
          <div className="min-w-0 flex-1">
            <h1 className="text-balance text-[1.45rem] font-extrabold leading-tight tracking-tight text-ink sm:text-[1.65rem]">
              {a.cargo}
            </h1>
            <div className="mt-2 flex flex-wrap items-center gap-x-2.5 gap-y-1.5 text-[0.88rem] text-muted">
              <span className="font-bold text-ink">{a.empresa}</span>
              <span
                className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[0.74rem] font-bold ${verdict.badgeClass}`}
              >
                {verdict.label}
              </span>
              <span className="text-[0.8rem] font-medium text-muted">
                Idioma: {a.idioma_vaga.toUpperCase()}
              </span>
              {run.created_at ? (
                <span className="tabular text-[0.8rem] font-medium text-muted">
                  · {run.created_at}
                </span>
              ) : null}
            </div>
          </div>

          <div
            aria-label={`Score ${a.nota_geral} de 100`}
            className="font-measure flex shrink-0 items-baseline gap-0.5"
          >
            <span className="text-[2.25rem] font-bold leading-none tracking-tight text-ink sm:text-[2.5rem]">
              {a.nota_geral}
            </span>
            <span className="text-[0.9rem] font-semibold text-muted">/100</span>
          </div>
        </div>

        <HeroMeasureTape score={a.nota_geral} veredito={a.veredito} />

        <p className="mt-4 max-w-[70ch] text-[0.92rem] leading-relaxed text-muted">
          {a.resumo_veredito}
        </p>

        {/* Status da Candidatura (faixa integrada sem cartão aninhado) */}
        <div className="mt-5 border-t border-line pt-4">
          <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
            <span className="text-[0.8rem] font-bold text-ink">
              Status da Candidatura
            </span>
            <div className="flex flex-wrap items-center gap-3 text-[0.76rem] text-muted">
              {run.applied_at ? (
                <span>
                  Aplicada em <strong className="tabular text-ink">{run.applied_at}</strong>
                </span>
              ) : null}
              <button
                type="button"
                onClick={() => setNotesOpen((v) => !v)}
                className="inline-flex items-center gap-1 font-bold text-indigo-ink hover:underline"
              >
                <Link2 className="h-3.5 w-3.5" aria-hidden="true" />
                Link e anotações
                {notesOpen ? (
                  <ChevronUp className="h-3.5 w-3.5" aria-hidden="true" />
                ) : (
                  <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
                )}
              </button>
            </div>
          </div>

          <div
            role="group"
            aria-label="Status da candidatura"
            className="flex flex-wrap gap-1.5"
          >
            {APPLICATION_STATUS_ORDER.map((statusKey) => {
              const meta = APPLICATION_STATUS_META[statusKey];
              const isActive = run.application_status === statusKey;
              return (
                <button
                  key={statusKey}
                  type="button"
                  aria-pressed={isActive}
                  disabled={savingApp}
                  onClick={() => void handleApplicationStatusClick(statusKey)}
                  className={`rounded-full border px-3 py-1 text-[0.76rem] font-bold transition duration-150 disabled:opacity-60 ${
                    isActive
                      ? meta.activeBtnClass
                      : 'border-line-strong bg-ground text-ink hover:border-ink/40 hover:bg-rail'
                  }`}
                >
                  {meta.label}
                </button>
              );
            })}
          </div>

          {notesOpen ? (
            <div className="mt-3 grid grid-cols-1 gap-2.5 pt-1 sm:grid-cols-2">
              <div className="flex flex-col gap-1">
                <label
                  htmlFor="app-url-input"
                  className="text-[0.74rem] font-bold text-ink"
                >
                  Link da vaga (opcional)
                </label>
                <div className="flex gap-1.5">
                  <input
                    id="app-url-input"
                    type="url"
                    value={appUrlDraft}
                    onChange={(e) => setAppUrlDraft(e.target.value)}
                    onBlur={() => void handleSaveApplicationMeta()}
                    placeholder="https://www.linkedin.com/jobs/view/..."
                    className={`${INPUT_CLASS} min-w-0 flex-1 px-2.5 py-1.5 text-[0.8rem]`}
                  />
                  {appUrlDraft.trim().startsWith('http') ? (
                    <a
                      href={appUrlDraft.trim()}
                      target="_blank"
                      rel="noopener noreferrer"
                      title="Abrir link da vaga"
                      className="inline-flex items-center justify-center rounded-lg border border-line-strong bg-ground px-2.5 text-muted transition hover:border-ink/40 hover:text-ink"
                    >
                      <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                    </a>
                  ) : null}
                </div>
              </div>

              <div className="flex flex-col gap-1">
                <label
                  htmlFor="app-notes-input"
                  className="text-[0.74rem] font-bold text-ink"
                >
                  Anotações (recrutador, etapa, feedback…)
                </label>
                <input
                  id="app-notes-input"
                  type="text"
                  value={appNotesDraft}
                  onChange={(e) => setAppNotesDraft(e.target.value)}
                  onBlur={() => void handleSaveApplicationMeta()}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      e.preventDefault();
                      void handleSaveApplicationMeta();
                    }
                  }}
                  placeholder="Ex: Entrevista técnica marcada para quinta às 15h"
                  className={`${INPUT_CLASS} w-full px-2.5 py-1.5 text-[0.8rem]`}
                />
              </div>
            </div>
          ) : null}
        </div>

        {run.is_busy ? (
          <LiveProgressBox
            message={run.progress_message}
            percent={run.progress_percent}
            startedAt={run.started_at}
            serverClockOffsetMs={serverClockOffsetMs}
            footnote="Alteração e exclusão ficam bloqueadas até a IA concluir. Você pode trocar de aba ou abrir outra vaga normalmente."
          />
        ) : null}

        <div className="mt-5 flex flex-wrap items-center gap-2.5 border-t border-line pt-4">
          <button
            type="button"
            onClick={handleGenerateClick}
            disabled={run.is_busy || submitting}
            title={run.is_busy ? 'Aguarde o processamento atual terminar' : undefined}
            className={`${BTN_PRIMARY_CLASS} py-2.5 text-[0.88rem]`}
          >
            <FileText className="h-4 w-4" aria-hidden="true" />
            {run.has_resume
              ? 'Regerar Currículo + Cover Letter'
              : 'Gerar Currículo + Cover Letter'}
          </button>

          {run.has_resume && run.status !== 'generating' ? (
            <>
              <a
                href={`/runs/${run.run_id}/pdf`}
                className={`${BTN_SECONDARY_CLASS} py-2.5`}
              >
                <Download className="h-4 w-4" aria-hidden="true" />
                Baixar PDF
              </a>
              <a
                href={`/runs/${run.run_id}/preview`}
                target="_blank"
                rel="noopener noreferrer"
                className={`${BTN_SECONDARY_CLASS} py-2.5`}
              >
                <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                Abrir HTML
              </a>
              {run.pdf_pages !== null ? (
                <span
                  className={`tabular rounded-full border px-2.5 py-1 text-[0.74rem] font-bold ${
                    run.pdf_pages === 1
                      ? 'border-ok-border bg-ok-soft text-ok'
                      : 'border-warn-border bg-warn-soft text-warn'
                  }`}
                >
                  {run.pdf_pages} {run.pdf_pages === 1 ? 'página' : 'páginas'}
                </span>
              ) : null}
            </>
          ) : null}

          <button
            type="button"
            onClick={() => onRequestDelete(run)}
            disabled={run.is_busy}
            title={run.is_busy ? 'Aguarde o processamento atual terminar' : undefined}
            className={`ml-auto ${BTN_DANGER_CLASS} py-2.5`}
          >
            <Trash2 className="h-4 w-4" aria-hidden="true" />
            Excluir
          </button>
        </div>
      </section>

      {/* Navegação por Abas — bandeja compacta no desktop e linha única rolável no mobile */}
      <nav
        role="tablist"
        aria-label="Seções da análise"
        className="flex flex-nowrap gap-1 overflow-x-auto rounded-xl border border-line bg-rail p-1.5 lg:w-fit"
      >
        {tabs.map((t) => {
          const active = activeTab === t.id;
          return (
            <button
              key={t.id}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => onTabChange(t.id)}
              className={`inline-flex shrink-0 items-center gap-2 whitespace-nowrap rounded-lg px-3.5 py-2 text-[0.84rem] font-bold transition duration-150 ${
                active
                  ? 'bg-ink text-ground shadow-[0_1px_2px_rgba(42,43,46,0.16)]'
                  : 'text-muted hover:bg-surface/80 hover:text-ink'
              }`}
            >
              <span>{t.label}</span>
              {t.pill ? (
                <span
                  className={`tabular rounded-full px-2 py-0.5 text-[0.7rem] font-bold ${
                    active ? 'bg-ground/15 text-ground' : 'bg-surface text-muted'
                  }`}
                >
                  {t.pill}
                </span>
              ) : null}
            </button>
          );
        })}
      </nav>

      {/* Aba 1: Score & Critérios (grade direta sobre o fundo sem cartões aninhados) */}
      {activeTab === 'score' ? (
        <section role="tabpanel" className="pt-1">
          <div className="mb-3.5 flex flex-wrap items-baseline justify-between gap-2 px-0.5">
            <h2 className="text-[1.08rem] font-extrabold text-ink">
              Detalhamento do Score
            </h2>
            <span className="text-[0.76rem] text-muted">
              Medidas por critério · <span className="font-measure">0–100</span>
            </span>
          </div>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            {a.criterios.map((c) => (
              <CriterionMeasureCard
                key={c.nome}
                name={c.nome}
                score={c.nota}
                justification={c.justificativa}
              />
            ))}
          </div>
        </section>
      ) : null}

      {/* Aba 2: Pontos Fortes, Gaps & ATS */}
      {activeTab === 'gaps' ? (
        <section role="tabpanel" className={`${PANEL_CLASS} p-6`}>
          <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
            <div>
              <h3 className="mb-3 text-[1.02rem] font-extrabold text-ink">Pontos Fortes</h3>
              <ul className="flex flex-col gap-2.5">
                {a.pontos_fortes.map((item, i) => (
                  <li key={i} className="flex items-start gap-2.5 text-[0.88rem] leading-relaxed text-ink">
                    <Check
                      className="mt-0.5 h-4 w-4 shrink-0 text-ok"
                      strokeWidth={2.6}
                      aria-hidden="true"
                    />
                    <span>{item}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div>
              <h3 className="mb-3 text-[1.02rem] font-extrabold text-ink">
                Gaps e Pontos de Atenção
              </h3>
              {a.gaps.length > 0 ? (
                <ul className="flex flex-col gap-2.5">
                  {a.gaps.map((item, i) => (
                    <li key={i} className="flex items-start gap-2.5 text-[0.88rem] leading-relaxed text-ink">
                      <AlertCircle
                        className="mt-0.5 h-4 w-4 shrink-0 text-warn"
                        aria-hidden="true"
                      />
                      <span>{item}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-[0.88rem] text-muted">Nenhum gap relevante identificado.</p>
              )}
            </div>
          </div>

          <div className="mt-6 border-t border-line pt-5">
            <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
              <span className="text-[0.88rem] font-extrabold text-ink">
                Palavras-chave ATS da vaga
              </span>
              {run.ats_coverage ? (
                <span
                  className={`font-measure rounded-full border px-2.5 py-0.5 text-[0.75rem] font-bold ${
                    run.ats_coverage.percent >= 70
                      ? 'border-ok-border bg-ok-soft text-ok'
                      : 'border-warn-border bg-warn-soft text-warn'
                  }`}
                >
                  {run.ats_coverage.matched}/{run.ats_coverage.total} no currículo (
                  {run.ats_coverage.percent}%)
                </span>
              ) : null}
            </div>
            {run.ats_coverage ? <AtsMeasureBar percent={run.ats_coverage.percent} /> : null}
            <div className="flex flex-wrap gap-2">
              {run.ats_coverage
                ? run.ats_coverage.keywords.map((kw) => (
                    <span
                      key={kw.term}
                      title={
                        kw.matched
                          ? 'Presente no currículo gerado'
                          : 'Não incluída no currículo gerado'
                      }
                      className={`inline-flex items-center gap-1 rounded-full border px-3 py-1 text-[0.8rem] font-semibold ${
                        kw.matched
                          ? 'border-ok-border bg-ok-soft text-ok'
                          : 'border-line bg-ground text-muted'
                      }`}
                    >
                      {kw.matched ? (
                        <Check className="h-3.5 w-3.5" strokeWidth={2.8} aria-hidden="true" />
                      ) : null}
                      {kw.term}
                    </span>
                  ))
                : a.palavras_chave_vaga.map((kw) => (
                    <span
                      key={kw}
                      className="rounded-full border border-line bg-ground px-3 py-1 text-[0.8rem] font-semibold text-ink"
                    >
                      {kw}
                    </span>
                  ))}
            </div>
          </div>
        </section>
      ) : null}

      {/* Aba 3: Currículo & PDF */}
      {activeTab === 'curriculo' ? (
        <section role="tabpanel" className={`${PANEL_CLASS} p-6`}>
          {run.status === 'generating' ? (
            <div className="flex flex-col items-center gap-2 py-12 text-center text-muted">
              <Loader2 className="h-6 w-6 animate-spin text-brand" aria-hidden="true" />
              <p className="font-bold text-ink">
                Gerando currículo adaptado, cover letter e PDF de 1 página…
              </p>
              <p className="text-[0.84rem]">
                Assim que terminar, o preview aparecerá automaticamente aqui.
              </p>
            </div>
          ) : run.has_resume && run.curriculo ? (
            <>
              <h3 className="mb-3 text-[1.06rem] font-extrabold text-ink">
                Currículo Adaptado ({run.curriculo.idioma.toUpperCase()})
              </h3>

              {run.exported_pdf_path ? (
                <div
                  translate="no"
                  className="mb-4 rounded-lg border border-ok-border bg-ok-soft px-3.5 py-2.5 text-[0.82rem] text-ok"
                >
                  <strong>PDF salvo na pasta padrão:</strong>{' '}
                  <code className="break-all font-mono text-[0.78rem]">
                    {run.exported_pdf_path}
                  </code>
                </div>
              ) : null}

              <ul className="mb-5 flex flex-col gap-2">
                {run.curriculo.notas_adaptacao.map((nota, i) => (
                  <li key={i} className="flex items-start gap-2 text-[0.86rem] text-ink">
                    <Check
                      className="mt-0.5 h-4 w-4 shrink-0 text-ok"
                      strokeWidth={2.4}
                      aria-hidden="true"
                    />
                    <span>{nota}</span>
                  </li>
                ))}
              </ul>

              <div className="overflow-hidden rounded-xl border border-line bg-rail p-3 sm:p-5">
                <iframe
                  src={`/runs/${run.run_id}/preview?v=${encodeURIComponent(run.updated_at)}`}
                  title="Preview do currículo adaptado"
                  className="mx-auto h-[1080px] w-full max-w-[820px] rounded-lg border border-line bg-white shadow-[0_4px_18px_rgba(42,43,46,0.08)]"
                />
              </div>
            </>
          ) : (
            <div className="flex flex-col items-center gap-4 py-12 text-center">
              <p className="text-[0.92rem] text-muted">
                Você ainda não gerou o currículo e a cover letter adaptados para esta vaga.
              </p>
              <button
                type="button"
                onClick={handleGenerateClick}
                disabled={run.is_busy || submitting}
                className={`${BTN_PRIMARY_CLASS} py-2.5 text-[0.88rem]`}
              >
                <FileText className="h-4 w-4" aria-hidden="true" />
                Gerar Currículo + Cover Letter
              </button>
            </div>
          )}
        </section>
      ) : null}

      {/* Aba 4: Cover Letter */}
      {activeTab === 'cover' ? (
        <section role="tabpanel" className={`${PANEL_CLASS} p-6`}>
          {run.status === 'generating' ? (
            <div className="flex flex-col items-center gap-2 py-12 text-center text-muted">
              <Loader2 className="h-6 w-6 animate-spin text-brand" aria-hidden="true" />
              <p className="font-bold text-ink">
                Gerando sua cover letter adaptada junto com o currículo…
              </p>
              <p className="text-[0.84rem]">
                Assim que terminar, ela aparecerá pronta para copiar aqui.
              </p>
            </div>
          ) : run.curriculo?.cover_letter ? (
            <>
              <div className="mb-4 flex flex-wrap items-center justify-between gap-2.5">
                <h3 className="text-[1.06rem] font-extrabold text-ink">
                  Cover Letter ({run.curriculo.idioma.toUpperCase()})
                </h3>
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => void copyText(coverDraft, 'Cover Letter')}
                    className={`${BTN_PRIMARY_CLASS} px-3.5 text-[0.82rem]`}
                  >
                    <Copy className="h-3.5 w-3.5" aria-hidden="true" />
                    Copiar Cover Letter
                  </button>
                  <button
                    type="button"
                    onClick={handleDownloadCoverPdfClick}
                    disabled={run.is_busy || exportingCoverPdf}
                    className={`${BTN_SECONDARY_CLASS} text-[0.82rem]`}
                  >
                    {exportingCoverPdf ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                    ) : (
                      <Download className="h-3.5 w-3.5" aria-hidden="true" />
                    )}
                    {exportingCoverPdf ? 'Gerando PDF…' : 'Gerar PDF'}
                  </button>
                  <a
                    href={`/runs/${run.run_id}/cover-letter`}
                    className={`${BTN_SECONDARY_CLASS} text-[0.82rem]`}
                  >
                    Baixar .txt
                  </a>
                </div>
              </div>

              {run.curriculo.cover_letter_assunto ? (
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-line bg-ground px-4 py-2.5 text-[0.86rem]">
                  <div>
                    <strong className="text-muted">Assunto:</strong>{' '}
                    <span className="text-ink">{run.curriculo.cover_letter_assunto}</span>
                  </div>
                  <button
                    type="button"
                    onClick={() =>
                      void copyText(run.curriculo?.cover_letter_assunto || '', 'Assunto')
                    }
                    className={`${BTN_SECONDARY_CLASS} px-2.5 py-1 text-[0.76rem]`}
                  >
                    <Copy className="h-3 w-3" aria-hidden="true" />
                    Copiar assunto
                  </button>
                </div>
              ) : null}

              <textarea
                value={coverDraft}
                onChange={(e) => setCoverDraft(e.target.value)}
                aria-label="Texto da Cover Letter"
                className={`${INPUT_CLASS} min-h-[340px] w-full resize-y p-4 text-[0.9rem] leading-relaxed`}
              />
              <p className="mt-2 max-w-[72ch] text-[0.78rem] text-muted">
                Ajuste qualquer frase acima se quiser antes de clicar em{' '}
                <strong className="text-ink">Copiar Cover Letter</strong> ou{' '}
                <strong className="text-ink">Gerar PDF</strong> (suas edições são salvas
                automaticamente no PDF).
              </p>
            </>
          ) : (
            <div className="flex flex-col items-center gap-4 py-12 text-center">
              <p className="text-[0.92rem] text-muted">
                A cover letter é gerada automaticamente junto com o currículo adaptado.
              </p>
              <button
                type="button"
                onClick={handleGenerateClick}
                disabled={run.is_busy || submitting}
                className={`${BTN_PRIMARY_CLASS} py-2.5 text-[0.88rem]`}
              >
                {run.has_resume
                  ? 'Regerar Currículo + Cover Letter'
                  : 'Gerar Currículo + Cover Letter'}
              </button>
            </div>
          )}
        </section>
      ) : null}

      {/* Aba 5: Descrição da Vaga */}
      {activeTab === 'vaga' ? (
        <section role="tabpanel" className={`${PANEL_CLASS} p-6`}>
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-[1.06rem] font-extrabold text-ink">Descrição da Vaga</h3>
            {run.is_busy ? (
              <span className="rounded-full border border-line bg-surface-tint px-2.5 py-0.5 text-[0.74rem] font-semibold text-muted">
                Edição bloqueada durante processamento
              </span>
            ) : isJobDirty ? (
              <span className="rounded-full border border-warn-border bg-warn-soft px-2.5 py-0.5 text-[0.74rem] font-bold text-warn">
                Alterações não salvas
              </span>
            ) : null}
          </div>
          <p className="mb-4 max-w-[72ch] text-[0.86rem] text-muted">
            Colou o texto errado ou pela metade? Edite abaixo para regerar o currículo ou reanalisar
            o score. Espaços extras e caracteres invisíveis são limpos automaticamente.
          </p>
          <textarea
            value={jobDraft}
            onChange={(e) => setJobDraft(e.target.value)}
            readOnly={run.is_busy}
            aria-label="Descrição da vaga"
            className={`${INPUT_CLASS} min-h-[280px] w-full resize-y p-4 text-[0.88rem] leading-relaxed read-only:opacity-75`}
          />
          <div className="mt-4 flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              onClick={() => void handleUpdateJob('regenerate')}
              disabled={run.is_busy || submitting}
              className={`${BTN_PRIMARY_CLASS} py-2.5`}
            >
              Salvar e Regerar Currículo
            </button>
            <button
              type="button"
              onClick={() => void handleUpdateJob('reanalyze')}
              disabled={run.is_busy || submitting}
              className={`${BTN_SECONDARY_CLASS} py-2.5`}
            >
              Salvar e Reanalisar Score
            </button>
          </div>
        </section>
      ) : null}
    </div>
  );
}
