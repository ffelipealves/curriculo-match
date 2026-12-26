import { useEffect, useRef, useState } from 'react';
import { Loader2, X } from 'lucide-react';
import type { RunDetail } from '../types';
import { BTN_SECONDARY_CLASS } from './ui';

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
        <h2 id="delete-modal-title" className="text-[1.1rem] font-extrabold text-ink">
          Excluir análise?
        </h2>
        <button
          type="button"
          onClick={onClose}
          aria-label="Fechar confirmação"
          className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-muted transition hover:bg-rail hover:text-ink"
        >
          <X className="h-5 w-5" aria-hidden="true" />
        </button>
      </div>
      <p className="text-[0.86rem] text-muted">
        Isso remove permanentemente o score, o currículo e a cover letter salvos para esta vaga.
      </p>
      <div className="mt-5 flex justify-end gap-2 border-t border-line pt-3.5">
        <button
          type="button"
          onClick={onClose}
          disabled={deleting}
          className={BTN_SECONDARY_CLASS}
        >
          Cancelar
        </button>
        <button
          type="button"
          onClick={() => void handleConfirm()}
          disabled={deleting}
          className="inline-flex items-center gap-1.5 rounded-lg bg-danger px-4 py-2 text-[0.84rem] font-bold text-white transition duration-150 hover:bg-[#962116] disabled:opacity-50"
        >
          {deleting ? <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" /> : null}
          {deleting ? 'Excluindo…' : 'Excluir vaga'}
        </button>
      </div>
    </dialog>
  );
}
