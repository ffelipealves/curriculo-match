import { useRef, useState } from 'react';
import { Check, ClipboardPaste, Loader2 } from 'lucide-react';
import { analyzeJob } from '../api';
import type { RunSummary } from '../types';

interface NewAnalysisViewProps {
  minJobChars: number;
  onJobQueued: (run: RunSummary) => void;
  onToast: (message: string, isError?: boolean) => void;
}

function createSubmissionId(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID().replace(/-/g, '');
  }
  return `${Date.now().toString(16)}${Math.random().toString(16).slice(2)}`;
}

export function NewAnalysisView({
  minJobChars,
  onJobQueued,
  onToast,
}: NewAnalysisViewProps) {
  const [empresa, setEmpresa] = useState('');
  const [vagaTexto, setVagaTexto] = useState('');
  const [submissionId, setSubmissionId] = useState<string>(() => createSubmissionId());
  const [phase, setPhase] = useState<'idle' | 'sending' | 'queued'>('idle');
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const trimmedLen = vagaTexto.trim().length;
  const isValid = trimmedLen >= minJobChars;
  const isSending = phase !== 'idle';

  async function handlePasteClipboard() {
    try {
      const text = await navigator.clipboard.readText();
      if (!text || !text.trim()) {
        onToast('Área de transferência vazia.', true);
        return;
      }
      setVagaTexto(text);
      textareaRef.current?.focus();
      onToast('Descrição colada da área de transferência.');
    } catch {
      textareaRef.current?.focus();
      onToast('Permissão negada pelo navegador — use Ctrl+V na caixa.', true);
    }
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (isSending) return;
    if (!isValid) {
      onToast(`Cole pelo menos ${minJobChars} caracteres da vaga.`, true);
      textareaRef.current?.focus();
      return;
    }

    setPhase('sending');
    try {
      const data = await analyzeJob({
        empresa,
        vaga_texto: vagaTexto,
        submission_id: submissionId,
      });

      onJobQueued(data.run);
      setPhase('queued');
      setEmpresa('');
      setVagaTexto('');
      setSubmissionId(data.next_submission_id || createSubmissionId());
      onToast('Vaga enviada para a barra lateral — analisando em segundo plano.');

      await new Promise((r) => setTimeout(r, 320));
      setPhase('idle');
      textareaRef.current?.focus();
    } catch (err) {
      setPhase('idle');
      onToast(err instanceof Error ? err.message : 'Erro ao enviar a vaga.', true);
    }
  }

  return (
    <section
      className={`flex h-full min-h-[calc(100vh-4rem)] flex-col rounded-2xl border border-[#dbe3ee] bg-white p-6 shadow-xs transition-opacity sm:p-7 ${
        phase === 'sending' ? 'opacity-90' : ''
      }`}
    >
      <div className="mb-5">
        <h2 className="text-[1.25rem] font-extrabold tracking-tight text-slate-900">
          Nova Análise de Vaga
        </h2>
        <p className="mt-1 text-[0.9rem] text-slate-600">
          Cole uma vaga em Português ou Inglês. Ela entra na fila da barra lateral enquanto você
          continua enviando as próximas.
        </p>
      </div>

      <form onSubmit={handleSubmit} className="flex flex-1 flex-col gap-4" noValidate>
        <div className="flex flex-col gap-1.5">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <label htmlFor="empresa-input" className="text-[0.86rem] font-bold text-slate-800">
              Nome da empresa
            </label>
            <span className="text-[0.76rem] text-slate-500">
              Opcional — se vazio, a IA identifica na descrição
            </span>
          </div>
          <input
            type="text"
            id="empresa-input"
            value={empresa}
            onChange={(e) => setEmpresa(e.target.value)}
            maxLength={80}
            placeholder="Ex: Nubank, Mercado Livre, QuintoAndar…"
            autoComplete="off"
            disabled={isSending}
            className="w-full max-w-md rounded-xl border border-[#c5d1e0] bg-[#f8fafc] px-3.5 py-2.5 text-[0.9rem] text-slate-900 placeholder:text-slate-400 transition focus:border-[#0284c7] focus:bg-white focus:outline-none disabled:opacity-60"
          />
        </div>

        <div className="flex flex-1 flex-col gap-1.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <label htmlFor="vaga-textarea" className="text-[0.86rem] font-bold text-slate-800">
              Descrição da vaga
            </label>
            <div className="inline-flex items-center gap-2.5">
              <span className="text-[0.76rem] text-slate-500">
                Mínimo de {minJobChars} caracteres
              </span>
              <button
                type="button"
                onClick={handlePasteClipboard}
                disabled={isSending}
                title="Colar texto copiado da área de transferência"
                className="inline-flex items-center gap-1.5 rounded-lg border border-[#c5d1e0] bg-white px-2.5 py-1 text-[0.76rem] font-semibold text-slate-700 transition hover:bg-slate-50 disabled:opacity-50"
              >
                <ClipboardPaste className="h-3.5 w-3.5" aria-hidden="true" />
                Colar
              </button>
            </div>
          </div>

          <textarea
            ref={textareaRef}
            id="vaga-textarea"
            value={vagaTexto}
            onChange={(e) => setVagaTexto(e.target.value)}
            onKeyDown={(e) => {
              if ((e.ctrlKey || e.metaKey) && e.key === 'Enter' && isValid && !isSending) {
                e.preventDefault();
                void handleSubmit(e);
              }
            }}
            placeholder="Cole aqui o título, requisitos, stack e responsabilidades da vaga…"
            autoComplete="off"
            disabled={isSending}
            className="min-h-[300px] flex-1 resize-y rounded-xl border border-[#c5d1e0] bg-[#f8fafc] p-4 text-[0.92rem] leading-relaxed text-slate-900 placeholder:text-slate-400 transition focus:border-[#0284c7] focus:bg-white focus:outline-none disabled:opacity-60"
          />
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-3">
          <div className="flex flex-wrap items-center gap-3 text-[0.8rem]">
            <span
              aria-live="polite"
              className={`tabular font-semibold ${
                isValid
                  ? 'text-emerald-700'
                  : trimmedLen > 0
                    ? 'text-amber-700'
                    : 'text-slate-500'
              }`}
            >
              {isValid
                ? `${trimmedLen} caracteres — pronto para analisar`
                : `${trimmedLen} / ${minJobChars} caracteres mínimos`}
            </span>
            <span className="hidden text-slate-400 sm:inline">
              Atalho:{' '}
              <kbd className="rounded border border-slate-200 bg-slate-100 px-1.5 py-0.5 font-mono text-[0.72rem] text-slate-600">
                Ctrl
              </kbd>
              +
              <kbd className="rounded border border-slate-200 bg-slate-100 px-1.5 py-0.5 font-mono text-[0.72rem] text-slate-600">
                Enter
              </kbd>
            </span>
          </div>

          <button
            type="submit"
            disabled={!isValid || isSending}
            className={`inline-flex min-w-[168px] items-center justify-center gap-2 rounded-xl px-5 py-2.5 text-[0.9rem] font-bold text-white transition ${
              phase === 'queued'
                ? 'bg-emerald-600'
                : 'bg-[#1e3a5f] hover:bg-[#152b47] disabled:cursor-not-allowed disabled:bg-slate-300 disabled:text-slate-500'
            }`}
          >
            {phase === 'sending' ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                Enviando para a IA…
              </>
            ) : phase === 'queued' ? (
              <>
                <Check className="h-4 w-4" aria-hidden="true" />
                Adicionada à fila!
              </>
            ) : (
              'Analisar Vaga'
            )}
          </button>
        </div>
      </form>
    </section>
  );
}
