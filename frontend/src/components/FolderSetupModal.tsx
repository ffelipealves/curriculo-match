import { useEffect, useRef, useState } from 'react';
import { FolderOpen, Loader2, X } from 'lucide-react';
import { pickFolder, savePreferences } from '../api';
import type { PreferencesData } from '../types';
import { BTN_PRIMARY_CLASS, BTN_SECONDARY_CLASS, INPUT_CLASS } from './ui';

interface FolderSetupModalProps {
  open: boolean;
  prefs: PreferencesData | null;
  onClose: () => void;
  onSaved: (next: PreferencesData) => void;
  onToast: (message: string, isError?: boolean) => void;
}

export function FolderSetupModal({
  open,
  prefs,
  onClose,
  onSaved,
  onToast,
}: FolderSetupModalProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [profileDir, setProfileDir] = useState('');
  const [pdfDir, setPdfDir] = useState('');
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const [picking, setPicking] = useState<'profile' | 'pdf' | null>(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (open) {
      setProfileDir(prefs?.profile_dir ?? '');
      setPdfDir(prefs?.pdf_output_dir ?? '');
      setError('');
      if (!dialog.open) dialog.showModal();
    } else if (dialog.open) {
      dialog.close();
    }
  }, [open, prefs]);

  async function handlePick(field: 'profile' | 'pdf') {
    setPicking(field);
    try {
      const res = await pickFolder(
        field === 'profile' ? profileDir : pdfDir,
        field === 'profile'
          ? 'Escolher pasta do currículo base'
          : 'Escolher pasta padrão para salvar os PDFs'
      );
      if (!res.cancelled && res.path) {
        setError('');
        if (field === 'profile') setProfileDir(res.path);
        else setPdfDir(res.path);
      }
    } catch (err) {
      onToast(
        err instanceof Error ? err.message : 'Digite o caminho da pasta manualmente.',
        true
      );
    } finally {
      setPicking(null);
    }
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError('');
    if (!profileDir.trim()) {
      setError('Informe a pasta do seu currículo base.');
      return;
    }
    if (!pdfDir.trim()) {
      setError('Escolha a pasta padrão onde os PDFs serão salvos.');
      return;
    }

    setSaving(true);
    try {
      const fd = new FormData();
      fd.append('profile_dir', profileDir.trim());
      fd.append('pdf_output_dir', pdfDir.trim());
      const updated = await savePreferences(fd);
      onSaved(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Erro ao salvar pastas.');
    } finally {
      setSaving(false);
    }
  }

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby="folder-setup-title"
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      onClick={(e) => {
        if (e.target === dialogRef.current) onClose();
      }}
      className="app-dialog app-dialog-wide"
    >
      <div className="mb-1.5 flex items-center justify-between gap-3">
        <h2 id="folder-setup-title" className="text-[1.12rem] font-extrabold text-ink">
          Escolher pasta padrão para gerar PDFs
        </h2>
        <button
          type="button"
          onClick={onClose}
          aria-label="Fechar modal de pastas"
          className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-muted transition hover:bg-rail hover:text-ink"
        >
          <X className="h-5 w-5" aria-hidden="true" />
        </button>
      </div>
      <p className="mb-4 text-[0.85rem] text-muted">
        Para gerar os PDFs com seu currículo atualizado, confirme a pasta do currículo base e defina
        a pasta padrão onde os PDFs serão salvos. Você poderá alterar isso depois na engrenagem de
        configurações.
      </p>

      <form onSubmit={handleSubmit} className="flex flex-col gap-4">
        <div className="flex flex-col gap-1">
          <label htmlFor="setup-profile-dir" className="text-[0.82rem] font-bold text-ink">
            1. Pasta do currículo base (origem)
          </label>
          <div className="flex gap-2">
            <input
              type="text"
              id="setup-profile-dir"
              value={profileDir}
              onChange={(e) => setProfileDir(e.target.value)}
              placeholder="/home/usuario/Documentos/curriculo"
              autoComplete="off"
              required
              className={`${INPUT_CLASS} min-w-0 flex-1 font-mono text-[0.8rem]`}
            />
            <button
              type="button"
              onClick={() => void handlePick('profile')}
              disabled={picking !== null}
              className={`${BTN_SECONDARY_CLASS} shrink-0 px-3 text-[0.78rem]`}
            >
              {picking === 'profile' ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
              ) : (
                <FolderOpen className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              Escolher pasta…
            </button>
          </div>
          <span className="text-[0.72rem] text-muted">
            Precisa conter <code>curriculo/pt-br.md</code>, <code>curriculo/en.md</code> e{' '}
            <code>experiencias/detalhes-e-metricas.md</code>.
          </span>
        </div>

        <div className="flex flex-col gap-1">
          <label htmlFor="setup-pdf-dir" className="text-[0.82rem] font-bold text-ink">
            2. Pasta padrão para salvar os PDFs (destino)
          </label>
          <div className="flex gap-2">
            <input
              type="text"
              id="setup-pdf-dir"
              value={pdfDir}
              onChange={(e) => setPdfDir(e.target.value)}
              placeholder="/home/usuario/Documentos/curriculos-pdf"
              autoComplete="off"
              required
              className={`${INPUT_CLASS} min-w-0 flex-1 font-mono text-[0.8rem]`}
            />
            <button
              type="button"
              onClick={() => void handlePick('pdf')}
              disabled={picking !== null}
              className={`${BTN_SECONDARY_CLASS} shrink-0 px-3 text-[0.78rem]`}
            >
              {picking === 'pdf' ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
              ) : (
                <FolderOpen className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              Escolher pasta…
            </button>
          </div>
          <span className="text-[0.72rem] text-muted">
            Pasta padrão no seu computador onde os PDFs gerados serão exportados automaticamente.
          </span>
        </div>

        {error ? (
          <div
            role="alert"
            className="rounded-lg border border-danger-border bg-danger-soft px-3 py-2 text-[0.8rem] font-medium text-danger"
          >
            {error}
          </div>
        ) : null}

        <div className="mt-2 flex justify-end gap-2 border-t border-line pt-3.5">
          <button
            type="button"
            onClick={onClose}
            className={BTN_SECONDARY_CLASS}
          >
            Cancelar
          </button>
          <button
            type="submit"
            disabled={saving}
            className={BTN_PRIMARY_CLASS}
          >
            {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" /> : null}
            {saving ? 'Salvando…' : 'Salvar e continuar'}
          </button>
        </div>
      </form>
    </dialog>
  );
}
