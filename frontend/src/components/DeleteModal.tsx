import { useEffect, useRef, useState } from 'react';
import { Loader2, X } from 'lucide-react';
import type { RunDetail } from '../types';

interface DeleteModalProps {
  run: RunDetail | null;
  onClose: () => void;
  onConfirm: (run: RunDetail) => Promise<void>;
}

export function DeleteModal({ run, onClose, onConfirm }: DeleteModalProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [deleting, setDeleting] = useState(false);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (run) {
      setDeleting(false);
      if (!dialog.open) dialog.showModal();
    } else if (dialog.open) {
      dialog.close();
    }
  }, [run]);

  async function handleConfirm() {
    if (!run || deleting) return;
    setDeleting(true);
    try {
      await onConfirm(run);
    } finally {
      setDeleting(false);
    }
  }

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby="delete-modal-title"
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      onClick={(e) => {
        if (e.target === dialogRef.current) onClose();
      }}
      className="app-dialog"
    >
      <div className="mb-1.5 flex items-center justify-between gap-3">
        <h2 id="delete-modal-title" className="text-[1.08rem] font-extrabold text-slate-900">
          Excluir análise?
        </h2>
        <button
          type="button"
          onClick={onClose}
          aria-label="Fechar confirmação"
          className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-slate-500 transition hover:bg-slate-100 hover:text-slate-900"
        >
          <X className="h-5 w-5" aria-hidden="true" />
        </button>
      </div>
      <p className="text-[0.86rem] text-slate-600">
        Isso remove permanentemente o score, o currículo e a cover letter salvos para esta vaga.
      </p>
      <div className="mt-5 flex justify-end gap-2 border-t border-slate-100 pt-3.5">
        <button
          type="button"
          onClick={onClose}
          disabled={deleting}
          className="rounded-xl border border-[#c5d1e0] bg-white px-3.5 py-2 text-[0.84rem] font-bold text-slate-700 transition hover:bg-slate-50 disabled:opacity-50"
        >
          Cancelar
        </button>
        <button
          type="button"
          onClick={() => void handleConfirm()}
          disabled={deleting}
          className="inline-flex items-center gap-1.5 rounded-xl bg-red-600 px-4 py-2 text-[0.84rem] font-bold text-white transition hover:bg-red-700 disabled:opacity-50"
        >
          {deleting && <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />}
          {deleting ? 'Excluindo…' : 'Excluir vaga'}
        </button>
      </div>
    </dialog>
  );
}
