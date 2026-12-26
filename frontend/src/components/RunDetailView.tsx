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
      className="mt-4 rounded-xl border border-blue-200 bg-blue-50/70 p-4"
    >
      <div className="mb-2 flex items-center justify-between gap-2 text-[0.86rem] font-bold text-[#1e3a5f]">
        <span className="inline-flex items-center gap-2">
          <Loader2 className="h-4 w-4 shrink-0 animate-spin text-[#0284c7]" aria-hidden="true" />
          <span>{message || 'Processando com a IA…'}</span>
        </span>
        <span className="tabular text-[#0284c7]">{percent}%</span>
      </div>
      <div className="h-2 w-full overflow-hidden rounded-full bg-blue-100">
        <div
          className="h-full rounded-full bg-[#0284c7] transition-all duration-300"
          style={{ width: `${Math.max(4, percent)}%` }}
        />
      </div>
      <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 text-[0.76rem] text-slate-600">
        <span>{footnote}</span>
        <span>
          Tempo decorrido:{' '}
          <strong className="tabular text-slate-800">{formatElapsed(elapsedSec)}</strong>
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
        <section className="rounded-2xl border border-[#dbe3ee] bg-white p-6 shadow-xs">
          <div className="flex flex-col gap-2">
            <h2 className="text-[1.25rem] font-extrabold tracking-tight text-slate-900">
              {run.label}
            </h2>
            {run.empresa_informada && (
              <div className="text-[0.95rem] font-semibold text-slate-600">
                {run.empresa_informada}
              </div>
            )}
            <div className="mt-1 flex flex-wrap items-center gap-2">
              {run.is_busy ? (
                <span className="inline-flex items-center gap-1.5 rounded-full border border-blue-200 bg-blue-50 px-2.5 py-0.5 text-[0.76rem] font-bold text-blue-700">
                  <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                  {run.status === 'queued' ? 'Na fila' : 'Analisando vaga…'}
                </span>
              ) : (
                <span className="inline-flex items-center rounded-full border border-red-200 bg-red-50 px-2.5 py-0.5 text-[0.76rem] font-bold text-red-700">
                  Erro na análise
                </span>
              )}
              {run.created_at && (
                <span className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-0.5 text-[0.76rem] font-semibold text-slate-600">
                  {run.created_at}
                </span>
              )}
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
              {run.error_message && (
                <div
                  role="alert"
                  className="mt-4 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-[0.86rem] text-red-800"
                >
                  <strong>Falha na análise:</strong> {run.error_message}
                </div>
              )}
              <div className="mt-4 flex flex-wrap items-center gap-2.5">
                <button
                  type="button"
                  onClick={() => void handleRetry()}
                  disabled={submitting}
                  className="inline-flex items-center gap-2 rounded-xl bg-[#1e3a5f] px-4 py-2 text-[0.86rem] font-bold text-white transition hover:bg-[#152b47] disabled:opacity-50"
                >
                  <RotateCcw className="h-4 w-4" aria-hidden="true" />
                  Tentar novamente
                </button>
                <button
                  type="button"
                  onClick={() => onRequestDelete(run)}
                  className="ml-auto inline-flex items-center gap-1.5 rounded-xl border border-red-200 bg-white px-3.5 py-2 text-[0.84rem] font-bold text-red-700 transition hover:bg-red-50"
                >
                  <Trash2 className="h-4 w-4" aria-hidden="true" />
                  Excluir
                </button>
              </div>
            </>
          )}
        </section>

        <section className="rounded-2xl border border-[#dbe3ee] bg-white p-6 shadow-xs">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-[1rem] font-bold text-slate-900">Descrição da Vaga</h3>
            {run.is_busy && (
              <span className="rounded-full border border-slate-200 bg-slate-100 px-2.5 py-0.5 text-[0.74rem] font-semibold text-slate-600">
                Edição bloqueada durante processamento
              </span>
            )}
          </div>
          <textarea
            value={jobDraft}
            onChange={(e) => setJobDraft(e.target.value)}
            readOnly={run.is_busy}
            aria-label="Descrição da vaga"
            className="min-h-[240px] w-full resize-y rounded-xl border border-[#c5d1e0] bg-[#f8fafc] p-4 text-[0.88rem] leading-relaxed text-slate-800 focus:border-[#0284c7] focus:bg-white focus:outline-none read-only:opacity-75"
          />
          {!run.is_busy && (
            <div className="mt-3">
              <button
                type="button"
                onClick={() => void handleUpdateJob('reanalyze')}
                disabled={submitting}
                className="inline-flex items-center gap-2 rounded-xl bg-[#1e3a5f] px-4 py-2 text-[0.86rem] font-bold text-white transition hover:bg-[#152b47] disabled:opacity-50"
              >
                Salvar e Analisar Novamente
              </button>
            </div>
          )}
        </section>
      </div>
    );
  }

  // --- Estado 2: análise concluída ---
  const a = run.analise;
  const circumference = 226.19;
  const dashOffset = circumference * (1 - a.nota_geral / 100);
  const verdictStyles =
    a.veredito === 'forte'
      ? {
          badge: 'border-emerald-200 bg-emerald-50 text-emerald-700',
          stroke: '#15803d',
          label: 'Forte aderência',
        }
      : a.veredito === 'medio'
        ? {
            badge: 'border-amber-200 bg-amber-50 text-amber-700',
            stroke: '#b45309',
            label: 'Aderência média',
          }
        : {
            badge: 'border-red-200 bg-red-50 text-red-700',
            stroke: '#b91c1c',
            label: 'Baixa aderência',
          };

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
      {run.status === 'error' && run.error_message && (
        <div
          role="alert"
          className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-[0.86rem] text-red-800"
        >
          <strong>Falha no último processamento:</strong> {run.error_message}
        </div>
      )}

      {/* Cabeçalho e Resumo do Score */}
      <section className="rounded-2xl border border-[#dbe3ee] bg-white p-6 shadow-xs">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0 flex-1">
            <h2 className="text-[1.35rem] font-extrabold leading-snug tracking-tight text-slate-900">
              {a.cargo}
            </h2>
            <div className="mt-0.5 text-[0.98rem] font-semibold text-slate-600">{a.empresa}</div>
            <div className="mt-2.5 flex flex-wrap items-center gap-2">
              <span
                className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[0.76rem] font-bold ${verdictStyles.badge}`}
              >
                {verdictStyles.label}
              </span>
              <span className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-0.5 text-[0.76rem] font-semibold text-slate-600">
                Idioma: {a.idioma_vaga.toUpperCase()}
              </span>
              {run.created_at && (
                <span className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-0.5 text-[0.76rem] font-semibold text-slate-600">
                  {run.created_at}
                </span>
              )}
            </div>
          </div>

          <div
            aria-label={`Score ${a.nota_geral} de 100`}
            className="relative flex h-[84px] w-[84px] shrink-0 items-center justify-center"
          >
            <svg viewBox="0 0 84 84" className="h-full w-full -rotate-90" aria-hidden="true">
              <circle
                cx="42"
                cy="42"
                r="36"
                fill="none"
                stroke="#e2e8f0"
                strokeWidth="7"
              />
              <circle
                cx="42"
                cy="42"
                r="36"
                fill="none"
                stroke={verdictStyles.stroke}
                strokeWidth="7"
                strokeLinecap="round"
                strokeDasharray={circumference}
                strokeDashoffset={dashOffset}
              />
            </svg>
            <div className="tabular absolute inset-0 flex flex-col items-center justify-center leading-none">
              <span className="text-[1.4rem] font-extrabold text-slate-900">{a.nota_geral}</span>
              <span className="mt-0.5 text-[0.68rem] font-semibold text-slate-500">/100</span>
            </div>
          </div>
        </div>

        <p className="mt-4 max-w-3xl text-[0.93rem] leading-relaxed text-slate-700">
          {a.resumo_veredito}
        </p>

        {/* Status da Candidatura (funil rápido 1 clique) */}
        <div className="mt-4 rounded-xl border border-[#dbe3ee] bg-[#f8fafc] p-3.5">
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
            <span className="text-[0.78rem] font-bold text-slate-700">
              Status da Candidatura
            </span>
            <div className="flex flex-wrap items-center gap-3 text-[0.74rem] text-slate-500">
              {run.applied_at && (
                <span>
                  Aplicada em <strong className="text-slate-700">{run.applied_at}</strong>
                </span>
              )}
              <button
                type="button"
                onClick={() => setNotesOpen((v) => !v)}
                className="inline-flex items-center gap-1 font-semibold text-[#1e3a5f] hover:underline"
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
                  className={`rounded-full border px-3 py-1 text-[0.76rem] font-bold transition disabled:opacity-60 ${
                    isActive
                      ? meta.activeBtnClass
                      : 'border-[#c5d1e0] bg-white text-slate-700 hover:border-slate-400 hover:bg-slate-50'
                  }`}
                >
                  {meta.label}
                </button>
              );
            })}
          </div>

          {notesOpen && (
            <div className="mt-3 grid grid-cols-1 gap-2.5 border-t border-[#dbe3ee] pt-3 sm:grid-cols-2">
              <div className="flex flex-col gap-1">
                <label
                  htmlFor="app-url-input"
                  className="text-[0.74rem] font-bold text-slate-700"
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
                    className="min-w-0 flex-1 rounded-lg border border-[#c5d1e0] bg-white px-2.5 py-1.5 text-[0.8rem] text-slate-900 placeholder:text-slate-400 focus:border-[#0284c7] focus:outline-none"
                  />
                  {appUrlDraft.trim().startsWith('http') && (
                    <a
                      href={appUrlDraft.trim()}
                      target="_blank"
                      rel="noopener noreferrer"
                      title="Abrir link da vaga"
                      className="inline-flex items-center justify-center rounded-lg border border-[#c5d1e0] bg-white px-2.5 text-slate-600 transition hover:bg-slate-50 hover:text-slate-900"
                    >
                      <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                    </a>
                  )}
                </div>
              </div>

              <div className="flex flex-col gap-1">
                <label
                  htmlFor="app-notes-input"
                  className="text-[0.74rem] font-bold text-slate-700"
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
                  className="w-full rounded-lg border border-[#c5d1e0] bg-white px-2.5 py-1.5 text-[0.8rem] text-slate-900 placeholder:text-slate-400 focus:border-[#0284c7] focus:outline-none"
                />
              </div>
            </div>
          )}
        </div>

        {run.is_busy && (
          <LiveProgressBox
            message={run.progress_message}
            percent={run.progress_percent}
            startedAt={run.started_at}
            serverClockOffsetMs={serverClockOffsetMs}
            footnote="Alteração e exclusão ficam bloqueadas até a IA concluir. Você pode trocar de aba ou abrir outra vaga normalmente."
          />
        )}

        <div className="mt-5 flex flex-wrap items-center gap-2.5 border-t border-slate-100 pt-4">
          <button
            type="button"
            onClick={handleGenerateClick}
            disabled={run.is_busy || submitting}
            title={run.is_busy ? 'Aguarde o processamento atual terminar' : undefined}
            className="inline-flex items-center gap-2 rounded-xl bg-[#1e3a5f] px-4 py-2.5 text-[0.88rem] font-bold text-white transition hover:bg-[#152b47] disabled:cursor-not-allowed disabled:opacity-50"
          >
            <FileText className="h-4 w-4" aria-hidden="true" />
            {run.has_resume
              ? 'Regerar Currículo + Cover Letter'
              : 'Gerar Currículo + Cover Letter'}
          </button>

          {run.has_resume && run.status !== 'generating' && (
            <>
              <a
                href={`/runs/${run.run_id}/pdf`}
                className="inline-flex items-center gap-1.5 rounded-xl border border-[#c5d1e0] bg-white px-3.5 py-2.5 text-[0.86rem] font-bold text-slate-700 transition hover:bg-slate-50"
              >
                <Download className="h-4 w-4" aria-hidden="true" />
                Baixar PDF
              </a>
              <a
                href={`/runs/${run.run_id}/preview`}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1.5 rounded-xl border border-[#c5d1e0] bg-white px-3.5 py-2.5 text-[0.86rem] font-bold text-slate-700 transition hover:bg-slate-50"
              >
                <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                Abrir HTML
              </a>
              {run.pdf_pages !== null && (
                <span
                  className={`rounded-full border px-2.5 py-1 text-[0.75rem] font-bold ${
                    run.pdf_pages === 1
                      ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
                      : 'border-amber-200 bg-amber-50 text-amber-700'
                  }`}
                >
                  {run.pdf_pages} {run.pdf_pages === 1 ? 'página' : 'páginas'}
                </span>
              )}
            </>
          )}

          <button
            type="button"
            onClick={() => onRequestDelete(run)}
            disabled={run.is_busy}
            title={run.is_busy ? 'Aguarde o processamento atual terminar' : undefined}
            className="ml-auto inline-flex items-center gap-1.5 rounded-xl border border-red-200 bg-white px-3.5 py-2.5 text-[0.84rem] font-bold text-red-700 transition hover:bg-red-50 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Trash2 className="h-4 w-4" aria-hidden="true" />
            Excluir
          </button>
        </div>
      </section>

      {/* Navegação por Abas */}
      <nav
        role="tablist"
        aria-label="Seções da análise"
        className="flex flex-wrap gap-1.5 rounded-2xl border border-[#dbe3ee] bg-white p-1.5 shadow-xs"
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
              className={`inline-flex items-center gap-2 rounded-xl px-3.5 py-2 text-[0.84rem] font-bold transition ${
                active
                  ? 'bg-[#1e3a5f] text-white shadow-xs'
                  : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
              }`}
            >
              <span>{t.label}</span>
              {t.pill && (
                <span
                  className={`tabular rounded-full px-2 py-0.5 text-[0.7rem] font-bold ${
                    active ? 'bg-white/20 text-white' : 'bg-slate-100 text-slate-600'
                  }`}
                >
                  {t.pill}
                </span>
              )}
            </button>
          );
        })}
      </nav>

      {/* Aba 1: Score & Critérios */}
      {activeTab === 'score' && (
        <section role="tabpanel" className="rounded-2xl border border-[#dbe3ee] bg-white p-6 shadow-xs">
          <h3 className="mb-4 text-[1.05rem] font-extrabold text-slate-900">
            Detalhamento do Score
          </h3>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            {a.criterios.map((c) => (
              <div
                key={c.nome}
                className="rounded-xl border border-[#dbe3ee] bg-[#f8fafc] p-4"
              >
                <div className="mb-2 flex items-baseline justify-between gap-2 text-[0.9rem] font-bold text-slate-900">
                  <span>{c.nome}</span>
                  <span className="tabular text-[#1e3a5f]">{c.nota}/100</span>
                </div>
                <div className="mb-2.5 h-2 overflow-hidden rounded-full bg-slate-200" aria-hidden="true">
                  <div
                    className="h-full rounded-full bg-[#1e3a5f]"
                    style={{ width: `${c.nota}%` }}
                  />
                </div>
                <p className="text-[0.85rem] leading-relaxed text-slate-600">{c.justificativa}</p>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Aba 2: Pontos Fortes, Gaps & ATS */}
      {activeTab === 'gaps' && (
        <section role="tabpanel" className="rounded-2xl border border-[#dbe3ee] bg-white p-6 shadow-xs">
          <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
            <div>
              <h3 className="mb-3 text-[1.02rem] font-extrabold text-slate-900">Pontos Fortes</h3>
              <ul className="flex flex-col gap-2.5">
                {a.pontos_fortes.map((item, i) => (
                  <li key={i} className="flex items-start gap-2.5 text-[0.88rem] text-slate-700">
                    <Check
                      className="mt-0.5 h-4 w-4 shrink-0 text-emerald-700"
                      strokeWidth={2.6}
                      aria-hidden="true"
                    />
                    <span>{item}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div>
              <h3 className="mb-3 text-[1.02rem] font-extrabold text-slate-900">
                Gaps e Pontos de Atenção
              </h3>
              {a.gaps.length > 0 ? (
                <ul className="flex flex-col gap-2.5">
                  {a.gaps.map((item, i) => (
                    <li key={i} className="flex items-start gap-2.5 text-[0.88rem] text-slate-700">
                      <AlertCircle
                        className="mt-0.5 h-4 w-4 shrink-0 text-amber-600"
                        aria-hidden="true"
                      />
                      <span>{item}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-[0.88rem] text-slate-500">Nenhum gap relevante identificado.</p>
              )}
            </div>
          </div>

          <div className="mt-6 border-t border-slate-100 pt-5">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <span className="text-[0.86rem] font-extrabold text-slate-800">
                Palavras-chave ATS da vaga
              </span>
              {run.ats_coverage && (
                <span
                  className={`tabular rounded-full border px-2.5 py-0.5 text-[0.76rem] font-bold ${
                    run.ats_coverage.percent >= 70
                      ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
                      : 'border-amber-200 bg-amber-50 text-amber-700'
                  }`}
                >
                  {run.ats_coverage.matched}/{run.ats_coverage.total} no currículo (
                  {run.ats_coverage.percent}%)
                </span>
              )}
            </div>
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
                          ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
                          : 'border-slate-200 bg-slate-50 text-slate-500'
                      }`}
                    >
                      {kw.matched && <Check className="h-3.5 w-3.5" strokeWidth={2.8} aria-hidden="true" />}
                      {kw.term}
                    </span>
                  ))
                : a.palavras_chave_vaga.map((kw) => (
                    <span
                      key={kw}
                      className="rounded-full border border-[#dbe3ee] bg-[#f8fafc] px-3 py-1 text-[0.8rem] font-semibold text-slate-700"
                    >
                      {kw}
                    </span>
                  ))}
            </div>
          </div>
        </section>
      )}

      {/* Aba 3: Currículo & PDF */}
      {activeTab === 'curriculo' && (
        <section role="tabpanel" className="rounded-2xl border border-[#dbe3ee] bg-white p-6 shadow-xs">
          {run.status === 'generating' ? (
            <div className="flex flex-col items-center gap-2 py-12 text-center text-slate-600">
              <Loader2 className="h-6 w-6 animate-spin text-[#1e3a5f]" aria-hidden="true" />
              <p className="font-semibold text-slate-800">
                Gerando currículo adaptado, cover letter e PDF de 1 página…
              </p>
              <p className="text-[0.84rem]">
                Assim que terminar, o preview aparecerá automaticamente aqui.
              </p>
            </div>
          ) : run.has_resume && run.curriculo ? (
            <>
              <h3 className="mb-3 text-[1.05rem] font-extrabold text-slate-900">
                Currículo Adaptado ({run.curriculo.idioma.toUpperCase()})
              </h3>

              {run.exported_pdf_path && (
                <div
                  translate="no"
                  className="mb-4 rounded-xl border border-emerald-200 bg-emerald-50/70 px-3.5 py-2.5 text-[0.82rem] text-emerald-900"
                >
                  <strong>PDF salvo na pasta padrão:</strong>{' '}
                  <code className="break-all font-mono text-[0.78rem]">
                    {run.exported_pdf_path}
                  </code>
                </div>
              )}

              <ul className="mb-5 flex flex-col gap-2">
                {run.curriculo.notas_adaptacao.map((nota, i) => (
                  <li key={i} className="flex items-start gap-2 text-[0.86rem] text-slate-700">
                    <Check
                      className="mt-0.5 h-4 w-4 shrink-0 text-emerald-700"
                      strokeWidth={2.4}
                      aria-hidden="true"
                    />
                    <span>{nota}</span>
                  </li>
                ))}
              </ul>

              <div className="overflow-hidden rounded-xl border border-[#dbe3ee] bg-slate-100 p-3 sm:p-5">
                <iframe
                  src={`/runs/${run.run_id}/preview?v=${encodeURIComponent(run.updated_at)}`}
                  title="Preview do currículo adaptado"
                  className="mx-auto h-[1080px] w-full max-w-[820px] rounded-lg border border-slate-200 bg-white shadow-sm"
                />
              </div>
            </>
          ) : (
            <div className="flex flex-col items-center gap-4 py-12 text-center">
              <p className="text-[0.92rem] text-slate-600">
                Você ainda não gerou o currículo e a cover letter adaptados para esta vaga.
              </p>
              <button
                type="button"
                onClick={handleGenerateClick}
                disabled={run.is_busy || submitting}
                className="inline-flex items-center gap-2 rounded-xl bg-[#1e3a5f] px-4 py-2.5 text-[0.88rem] font-bold text-white transition hover:bg-[#152b47] disabled:opacity-50"
              >
                <FileText className="h-4 w-4" aria-hidden="true" />
                Gerar Currículo + Cover Letter
              </button>
            </div>
          )}
        </section>
      )}

      {/* Aba 4: Cover Letter */}
      {activeTab === 'cover' && (
        <section role="tabpanel" className="rounded-2xl border border-[#dbe3ee] bg-white p-6 shadow-xs">
          {run.status === 'generating' ? (
            <div className="flex flex-col items-center gap-2 py-12 text-center text-slate-600">
              <Loader2 className="h-6 w-6 animate-spin text-[#1e3a5f]" aria-hidden="true" />
              <p className="font-semibold text-slate-800">
                Gerando sua cover letter adaptada junto com o currículo…
              </p>
              <p className="text-[0.84rem]">
                Assim que terminar, ela aparecerá pronta para copiar aqui.
              </p>
            </div>
          ) : run.curriculo?.cover_letter ? (
            <>
              <div className="mb-4 flex flex-wrap items-center justify-between gap-2.5">
                <h3 className="text-[1.05rem] font-extrabold text-slate-900">
                  Cover Letter ({run.curriculo.idioma.toUpperCase()})
                </h3>
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => void copyText(coverDraft, 'Cover Letter')}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-[#1e3a5f] px-3.5 py-2 text-[0.82rem] font-bold text-white transition hover:bg-[#152b47]"
                  >
                    <Copy className="h-3.5 w-3.5" aria-hidden="true" />
                    Copiar Cover Letter
                  </button>
                  <button
                    type="button"
                    onClick={handleDownloadCoverPdfClick}
                    disabled={run.is_busy || exportingCoverPdf}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-[#c5d1e0] bg-white px-3.5 py-2 text-[0.82rem] font-bold text-slate-700 transition hover:bg-slate-50 disabled:opacity-50"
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
                    className="inline-flex items-center gap-1.5 rounded-xl border border-[#c5d1e0] bg-white px-3.5 py-2 text-[0.82rem] font-bold text-slate-700 transition hover:bg-slate-50"
                  >
                    Baixar .txt
                  </a>
                </div>
              </div>

              {run.curriculo.cover_letter_assunto && (
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#dbe3ee] bg-[#f8fafc] px-4 py-2.5 text-[0.86rem]">
                  <div>
                    <strong className="text-slate-600">Assunto:</strong>{' '}
                    <span className="text-slate-900">{run.curriculo.cover_letter_assunto}</span>
                  </div>
                  <button
                    type="button"
                    onClick={() =>
                      void copyText(run.curriculo?.cover_letter_assunto || '', 'Assunto')
                    }
                    className="inline-flex items-center gap-1.5 rounded-lg border border-[#c5d1e0] bg-white px-2.5 py-1 text-[0.76rem] font-bold text-slate-700 transition hover:bg-slate-50"
                  >
                    <Copy className="h-3 w-3" aria-hidden="true" />
                    Copiar assunto
                  </button>
                </div>
              )}

              <textarea
                value={coverDraft}
                onChange={(e) => setCoverDraft(e.target.value)}
                aria-label="Texto da Cover Letter"
                className="min-h-[340px] w-full resize-y rounded-xl border border-[#c5d1e0] bg-[#f8fafc] p-4 text-[0.9rem] leading-relaxed text-slate-900 focus:border-[#0284c7] focus:bg-white focus:outline-none"
              />
              <p className="mt-2 text-[0.78rem] text-slate-500">
                Ajuste qualquer frase acima se quiser antes de clicar em{' '}
                <strong>Copiar Cover Letter</strong> ou <strong>Gerar PDF</strong> (suas edições são
                salvas automaticamente no PDF).
              </p>
            </>
          ) : (
            <div className="flex flex-col items-center gap-4 py-12 text-center">
              <p className="text-[0.92rem] text-slate-600">
                A cover letter é gerada automaticamente junto com o currículo adaptado.
              </p>
              <button
                type="button"
                onClick={handleGenerateClick}
                disabled={run.is_busy || submitting}
                className="inline-flex items-center gap-2 rounded-xl bg-[#1e3a5f] px-4 py-2.5 text-[0.88rem] font-bold text-white transition hover:bg-[#152b47] disabled:opacity-50"
              >
                {run.has_resume
                  ? 'Regerar Currículo + Cover Letter'
                  : 'Gerar Currículo + Cover Letter'}
              </button>
            </div>
          )}
        </section>
      )}

      {/* Aba 5: Descrição da Vaga */}
      {activeTab === 'vaga' && (
        <section role="tabpanel" className="rounded-2xl border border-[#dbe3ee] bg-white p-6 shadow-xs">
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-[1.05rem] font-extrabold text-slate-900">Descrição da Vaga</h3>
            {run.is_busy ? (
              <span className="rounded-full border border-slate-200 bg-slate-100 px-2.5 py-0.5 text-[0.74rem] font-semibold text-slate-600">
                Edição bloqueada durante processamento
              </span>
            ) : isJobDirty ? (
              <span className="rounded-full border border-amber-200 bg-amber-50 px-2.5 py-0.5 text-[0.74rem] font-bold text-amber-700">
                Alterações não salvas
              </span>
            ) : null}
          </div>
          <p className="mb-4 text-[0.86rem] text-slate-600">
            Colou o texto errado ou pela metade? Edite abaixo para regerar o currículo ou reanalisar
            o score. Espaços extras e caracteres invisíveis são limpos automaticamente.
          </p>
          <textarea
            value={jobDraft}
            onChange={(e) => setJobDraft(e.target.value)}
            readOnly={run.is_busy}
            aria-label="Descrição da vaga"
            className="min-h-[280px] w-full resize-y rounded-xl border border-[#c5d1e0] bg-[#f8fafc] p-4 text-[0.88rem] leading-relaxed text-slate-900 focus:border-[#0284c7] focus:bg-white focus:outline-none read-only:opacity-75"
          />
          <div className="mt-4 flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              onClick={() => void handleUpdateJob('regenerate')}
              disabled={run.is_busy || submitting}
              className="inline-flex items-center gap-2 rounded-xl bg-[#1e3a5f] px-4 py-2.5 text-[0.86rem] font-bold text-white transition hover:bg-[#152b47] disabled:opacity-50"
            >
              Salvar e Regerar Currículo
            </button>
            <button
              type="button"
              onClick={() => void handleUpdateJob('reanalyze')}
              disabled={run.is_busy || submitting}
              className="inline-flex items-center gap-2 rounded-xl border border-[#c5d1e0] bg-white px-4 py-2.5 text-[0.86rem] font-bold text-slate-700 transition hover:bg-slate-50 disabled:opacity-50"
            >
              Salvar e Reanalisar Score
            </button>
          </div>
        </section>
      )}
    </div>
  );
}
