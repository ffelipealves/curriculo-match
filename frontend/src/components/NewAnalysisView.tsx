import { useRef, useState } from 'react';
import { Check, ClipboardPaste, Loader2 } from 'lucide-react';
import { analyzeJob } from '../api';
import type { RunSummary } from '../types';
import { BTN_PRIMARY_CLASS, BTN_SECONDARY_CLASS, INPUT_CLASS, PANEL_CLASS } from './ui';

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
      className={`${PANEL_CLASS} flex h-full min-h-[calc(100vh-4rem)] flex-col p-6 transition-opacity sm:p-7 ${
        phase === 'sending' ? 'opacity-90' : ''
      }`}
    >
      <div className="mb-6 border-b border-line pb-4">
        <h1 className="text-balance text-[1.45rem] font-extrabold tracking-tight text-ink">
          Nova Análise de Vaga
        </h1>
        <p className="mt-1 max-w-[68ch] text-[0.9rem] text-muted">
          Cole uma vaga em Português ou Inglês. Ela entra na fila da barra lateral enquanto você
          continua enviando as próximas.
        </p>
      </div>

      <form onSubmit={handleSubmit} className="flex flex-1 flex-col gap-5" noValidate>
        <div className="flex flex-col gap-1.5">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <label htmlFor="empresa-input" className="text-[0.86rem] font-bold text-ink">
              Nome da empresa
            </label>
            <span className="text-[0.76rem] text-muted">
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
            className={`${INPUT_CLASS} w-full max-w-md px-3.5 py-2.5 text-[0.9rem]`}
          />
        </div>

        <div className="flex flex-1 flex-col gap-1.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <label htmlFor="vaga-textarea" className="text-[0.86rem] font-bold text-ink">
              Descrição da vaga
            </label>
            <div className="inline-flex items-center gap-2.5">
              <span className="text-[0.76rem] text-muted">
                Mínimo de <span className="tabular font-semibold text-ink">{minJobChars}</span> caracteres
              </span>
              <button
                type="button"
                onClick={handlePasteClipboard}
                disabled={isSending}
                title="Colar texto copiado da área de transferência"
                className={`${BTN_SECONDARY_CLASS} px-2.5 py-1 text-[0.76rem]`}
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
            className={`${INPUT_CLASS} min-h-[300px] flex-1 resize-y p-4 text-[0.92rem] leading-relaxed`}
          />
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line pt-4">
          <div className="flex flex-wrap items-center gap-3 text-[0.8rem]">
            <span
              aria-live="polite"
              className={`tabular font-semibold ${
                isValid
                  ? 'text-ok'
                  : trimmedLen > 0
                    ? 'text-warn'
                    : 'text-muted'
              }`}
            >
              {isValid
                ? `${trimmedLen} caracteres — pronto para analisar`
                : `${trimmedLen} / ${minJobChars} caracteres mínimos`}
            </span>
            <span className="hidden text-muted sm:inline">
              Atalho:{' '}
              <kbd className="font-measure rounded border border-line-strong bg-rail px-1.5 py-0.5 text-[0.72rem] text-ink">
                Ctrl
              </kbd>
              +
              <kbd className="font-measure rounded border border-line-strong bg-rail px-1.5 py-0.5 text-[0.72rem] text-ink">
                Enter
              </kbd>
            </span>
          </div>

          <button
            type="submit"
            disabled={!isValid || isSending}
            className={`min-w-[172px] px-5 py-2.5 text-[0.9rem] ${
              phase === 'queued'
                ? 'inline-flex items-center justify-center gap-2 rounded-lg bg-ok font-bold text-white transition duration-150'
                : BTN_PRIMARY_CLASS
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
