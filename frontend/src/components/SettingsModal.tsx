import { useEffect, useRef, useState } from 'react';
import { FolderOpen, Loader2, RefreshCw, X } from 'lucide-react';
import { pickFolder, savePreferences } from '../api';
import type { EffortLevel, PreferencesData, ProviderId, UsageData } from '../types';

interface SettingsModalProps {
  open: boolean;
  prefs: PreferencesData | null;
  usage: UsageData | null;
  usageError: string | null;
  usageLoading: boolean;
  onClose: () => void;
  onPreferencesSaved: (next: PreferencesData) => void;
  onRefreshUsage: (force?: boolean) => void;
  onToast: (message: string, isError?: boolean) => void;
}

function quotaFillClass(pct: number): string {
  if (pct >= 50) return 'bg-emerald-600';
  if (pct >= 20) return 'bg-amber-500';
  return 'bg-red-600';
}

function formatResetTime(iso: string): string {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  const now = new Date();
  const sameDay = d.toDateString() === now.toDateString();
  const timeFmt = new Intl.DateTimeFormat('pt-BR', {
    hour: '2-digit',
    minute: '2-digit',
  }).format(d);
  if (sameDay) return `renova às ${timeFmt}`;
  const dateFmt = new Intl.DateTimeFormat('pt-BR', {
    day: '2-digit',
    month: '2-digit',
  }).format(d);
  return `renova em ${dateFmt} às ${timeFmt}`;
}

const EFFORT_ITEMS: { value: EffortLevel; label: string; scoreSub: string; tailorSub: string }[] = [
  { value: 'low', label: 'Low', scoreSub: 'Mais rápido', tailorSub: 'Mais rápido' },
  { value: 'medium', label: 'Medium', scoreSub: 'Equilibrado', tailorSub: 'Equilibrado' },
  { value: 'high', label: 'High', scoreSub: 'Mais profundo', tailorSub: 'Mais capricho' },
];

export function SettingsModal({
  open,
  prefs,
  usage,
  usageError,
  usageLoading,
  onClose,
  onPreferencesSaved,
  onRefreshUsage,
  onToast,
}: SettingsModalProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);

  const [selectedProvider, setSelectedProvider] = useState<ProviderId>('agy');
  const [scoreEffort, setScoreEffort] = useState<EffortLevel>('low');
  const [tailorEffort, setTailorEffort] = useState<EffortLevel>('medium');
  const [models, setModels] = useState({
    agy_model: '',
    codex_model: '',
    claude_model: '',
    gemini_api_model: '',
    openai_api_model: '',
    anthropic_api_model: '',
  });
  const [openaiBaseUrl, setOpenaiBaseUrl] = useState('https://api.openai.com/v1');
  const [apiKeysDraft, setApiKeysDraft] = useState({
    gemini_api: '',
    openai_api: '',
    anthropic_api: '',
  });
  const [profileDir, setProfileDir] = useState('');
  const [pdfOutputDir, setPdfOutputDir] = useState('');

  const [pickingField, setPickingField] = useState<'profile' | 'pdf' | null>(null);
  const [aiError, setAiError] = useState('');
  const [folderError, setFolderError] = useState('');
  const [saveStatus, setSaveStatus] = useState<{
    text: string;
    tone: 'idle' | 'saving' | 'saved' | 'warn' | 'error';
  }>({ text: 'As alterações são salvas automaticamente.', tone: 'idle' });

  const debounceRef = useRef<number | null>(null);
  const savingRef = useRef(false);
  const pendingRef = useRef(false);

  // Ref com o estado mais recente para evitar closures defasadas na fila de auto-save
  const latestStateRef = useRef({
    selectedProvider,
    scoreEffort,
    tailorEffort,
    models,
    openaiBaseUrl,
    apiKeysDraft,
    profileDir,
    pdfOutputDir,
    prefs,
  });
  latestStateRef.current = {
    selectedProvider,
    scoreEffort,
    tailorEffort,
    models,
    openaiBaseUrl,
    apiKeysDraft,
    profileDir,
    pdfOutputDir,
    prefs,
  };

  // Sincroniza estado ao abrir o modal
  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;

    if (open) {
      if (prefs) {
        setSelectedProvider(prefs.ai_provider);
        setScoreEffort(prefs.score_effort);
        setTailorEffort(prefs.tailor_effort);
        setModels({ ...prefs.models });
        setOpenaiBaseUrl(prefs.openai_base_url);
        setProfileDir(prefs.profile_dir);
        setPdfOutputDir(prefs.pdf_output_dir);
        setApiKeysDraft({ gemini_api: '', openai_api: '', anthropic_api: '' });
      }
      setAiError('');
      setFolderError('');
      setSaveStatus({ text: 'As alterações são salvas automaticamente.', tone: 'idle' });

      if (!dialog.open) dialog.showModal();
      if ((prefs?.ai_provider || 'agy') === 'agy') {
        onRefreshUsage(false);
      }
    } else if (dialog.open) {
      dialog.close();
    }
  }, [open]);

  function isApiProviderReady(pid: ProviderId, state = latestStateRef.current): boolean {
    if (pid !== 'gemini_api' && pid !== 'openai_api' && pid !== 'anthropic_api') return true;
    const providerMeta = state.prefs?.providers.find((p) => p.id === pid);
    if (providerMeta?.ready) return true;
    if (state.apiKeysDraft[pid].trim()) return true;
    if (
      pid === 'openai_api' &&
      state.openaiBaseUrl.trim() &&
      !state.openaiBaseUrl.trim().startsWith('https://api.openai.com')
    ) {
      return true;
    }
    return false;
  }

  async function persistNow(
    overrides?: {
      selectedProvider?: ProviderId;
      scoreEffort?: EffortLevel;
      tailorEffort?: EffortLevel;
      profileDir?: string;
      pdfOutputDir?: string;
      clearKey?: 'gemini_api' | 'openai_api' | 'anthropic_api';
    },
    silent = false
  ) {
    if (debounceRef.current !== null) {
      window.clearTimeout(debounceRef.current);
      debounceRef.current = null;
    }
    if (savingRef.current) {
      pendingRef.current = true;
      return;
    }

    const st = {
      ...latestStateRef.current,
      selectedProvider: overrides?.selectedProvider ?? latestStateRef.current.selectedProvider,
      scoreEffort: overrides?.scoreEffort ?? latestStateRef.current.scoreEffort,
      tailorEffort: overrides?.tailorEffort ?? latestStateRef.current.tailorEffort,
      profileDir: overrides?.profileDir ?? latestStateRef.current.profileDir,
      pdfOutputDir: overrides?.pdfOutputDir ?? latestStateRef.current.pdfOutputDir,
    };

    const currentActive = st.prefs?.ai_provider ?? 'agy';
    const waitingForApiKey =
      !overrides?.clearKey && !isApiProviderReady(st.selectedProvider, st);

    const fd = new FormData();
    fd.append('ai_provider', waitingForApiKey ? currentActive : st.selectedProvider);
    fd.append('score_effort', st.scoreEffort);
    fd.append('tailor_effort', st.tailorEffort);
    fd.append('profile_dir', st.profileDir);
    fd.append('pdf_output_dir', st.pdfOutputDir);
    fd.append('agy_model', st.models.agy_model);
    fd.append('codex_model', st.models.codex_model);
    fd.append('claude_model', st.models.claude_model);
    fd.append('gemini_api_model', st.models.gemini_api_model);
    fd.append('openai_api_model', st.models.openai_api_model);
    fd.append('anthropic_api_model', st.models.anthropic_api_model);
    fd.append('openai_base_url', st.openaiBaseUrl);

    const sentKeys = {
      gemini_api: st.apiKeysDraft.gemini_api.trim(),
      openai_api: st.apiKeysDraft.openai_api.trim(),
      anthropic_api: st.apiKeysDraft.anthropic_api.trim(),
    };
    if (sentKeys.gemini_api) fd.append('gemini_api_key', sentKeys.gemini_api);
    if (sentKeys.openai_api) fd.append('openai_api_key', sentKeys.openai_api);
    if (sentKeys.anthropic_api) fd.append('anthropic_api_key', sentKeys.anthropic_api);
    if (overrides?.clearKey) {
      fd.append(`clear_${overrides.clearKey}_key`, '1');
    }

    savingRef.current = true;
    setAiError('');
    setFolderError('');
    setSaveStatus({ text: 'Salvando…', tone: 'saving' });

    try {
      const updated = await savePreferences(fd);
      onPreferencesSaved(updated);

      // Normaliza agy_model se o usuário não estiver focado nele
      const activeId = document.activeElement?.id || '';
      if (activeId !== 'settings-agy-model') {
        setModels((prev) => ({ ...prev, agy_model: updated.models.agy_model }));
      }
      // Limpa inputs de senha cujas chaves acabaram de ser salvas
      setApiKeysDraft((prev) => ({
        gemini_api:
          sentKeys.gemini_api && prev.gemini_api.trim() === sentKeys.gemini_api
            ? ''
            : prev.gemini_api,
        openai_api:
          sentKeys.openai_api && prev.openai_api.trim() === sentKeys.openai_api
            ? ''
            : prev.openai_api,
        anthropic_api:
          sentKeys.anthropic_api && prev.anthropic_api.trim() === sentKeys.anthropic_api
            ? ''
            : prev.anthropic_api,
      }));

      setSaveStatus(
        waitingForApiKey
          ? { text: '✓ Salvo (cole a chave para ativar a API selecionada)', tone: 'warn' }
          : { text: '✓ Salvo automaticamente', tone: 'saved' }
      );
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Erro ao salvar configurações.';
      if (msg.toLowerCase().includes('pasta') || msg.toLowerCase().includes('pdf')) {
        setFolderError(msg);
      } else {
        setAiError(msg);
      }
      setSaveStatus({ text: 'Não foi possível salvar.', tone: 'error' });
      if (!silent) onToast(msg, true);
    } finally {
      savingRef.current = false;
      if (pendingRef.current) {
        pendingRef.current = false;
        void persistNow(undefined, true);
      }
    }
  }

  function scheduleAutoSave(delayMs = 600) {
    if (debounceRef.current !== null) {
      window.clearTimeout(debounceRef.current);
    }
    setSaveStatus({ text: 'Alteração pendente…', tone: 'saving' });
    debounceRef.current = window.setTimeout(() => {
      debounceRef.current = null;
      void persistNow(undefined, true);
    }, delayMs);
  }

  function handleDialogClose() {
    if (debounceRef.current !== null) {
      void persistNow(undefined, true);
    }
    onClose();
  }

  async function handlePickFolder(field: 'profile' | 'pdf') {
    setPickingField(field);
    try {
      const initial = field === 'profile' ? profileDir : pdfOutputDir;
      const title =
        field === 'profile'
          ? 'Escolher pasta do currículo base'
          : 'Escolher pasta padrão para salvar os PDFs';
      const res = await pickFolder(initial, title);
      if (!res.cancelled && res.path) {
        if (field === 'profile') {
          setProfileDir(res.path);
          void persistNow({ profileDir: res.path });
        } else {
          setPdfOutputDir(res.path);
          void persistNow({ pdfOutputDir: res.path });
        }
      }
    } catch (err) {
      onToast(
        err instanceof Error ? err.message : 'Digite o caminho da pasta manualmente.',
        true
      );
    } finally {
      setPickingField(null);
    }
  }

  const cliProviders = prefs?.providers.filter((p) => p.kind === 'cli') ?? [];
  const apiProviders = prefs?.providers.filter((p) => p.kind === 'api') ?? [];
  const currentMeta = prefs?.providers.find((p) => p.id === selectedProvider) ?? null;
  const effortSupported = ['agy', 'codex', 'claude', 'openai_api'].includes(selectedProvider);

  const statusToneClass =
    saveStatus.tone === 'saving'
      ? 'text-[#0284c7] font-semibold'
      : saveStatus.tone === 'saved'
        ? 'text-emerald-700 font-semibold'
        : saveStatus.tone === 'warn'
          ? 'text-amber-700 font-semibold'
          : saveStatus.tone === 'error'
            ? 'text-red-700 font-semibold'
            : 'text-slate-500';

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby="settings-modal-title"
      onCancel={(e) => {
        e.preventDefault();
        handleDialogClose();
      }}
      onClick={(e) => {
        if (e.target === dialogRef.current) handleDialogClose();
      }}
      className="app-dialog app-dialog-wide"
    >
      <div className="mb-1.5 flex items-center justify-between gap-3">
        <h2 id="settings-modal-title" className="text-[1.12rem] font-extrabold text-slate-900">
          Configurações
        </h2>
        <button
          type="button"
          onClick={handleDialogClose}
          aria-label="Fechar configurações"
          className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-slate-500 transition hover:bg-slate-100 hover:text-slate-900"
        >
          <X className="h-5 w-5" aria-hidden="true" />
        </button>
      </div>
      <p className="mb-4 text-[0.84rem] text-slate-600">
        Escolha qual IA usar (CLI local com seus créditos ou API direta), ajuste o esforço e
        configure as pastas padrão.
      </p>

      {prefs && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void persistNow();
          }}
          className="flex flex-col gap-5"
        >
          {/* 1. Motor de IA */}
          <div className="border-b border-slate-100 pb-4">
            <div className="mb-1.5 text-[0.7rem] font-bold uppercase tracking-wider text-slate-500">
              CLIs locais (créditos da sua conta/assinatura)
            </div>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
              {cliProviders.map((p) => {
                const checked = selectedProvider === p.id;
                return (
                  <button
                    key={p.id}
                    type="button"
                    role="radio"
                    aria-checked={checked}
                    onClick={() => {
                      setSelectedProvider(p.id);
                      setAiError('');
                      if (p.id === 'agy') onRefreshUsage(false);
                      void persistNow({ selectedProvider: p.id });
                    }}
                    className={`flex min-h-[62px] flex-col items-start gap-1 rounded-xl border px-3 py-2 text-left transition ${
                      checked
                        ? 'border-[#1e3a5f] bg-[#edf3fa] shadow-[0_0_0_2px_rgba(30,58,95,0.12)]'
                        : 'border-[#c5d1e0] bg-[#f8fafc] hover:border-slate-400'
                    }`}
                  >
                    <span
                      translate="no"
                      className={`text-[0.82rem] font-bold ${
                        checked ? 'text-[#1e3a5f]' : 'text-slate-900'
                      }`}
                    >
                      {p.short_label}
                    </span>
                    <span
                      className={`rounded-full border px-1.5 py-0.5 text-[0.67rem] font-bold ${
                        p.installed
                          ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
                          : 'border-amber-200 bg-amber-50 text-amber-700'
                      }`}
                    >
                      {p.installed ? 'Instalado' : 'Não no PATH'}
                    </span>
                  </button>
                );
              })}
            </div>

            <div className="mb-1.5 mt-3 text-[0.7rem] font-bold uppercase tracking-wider text-slate-500">
              APIs diretas (sua chave de API)
            </div>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
              {apiProviders.map((p) => {
                const checked = selectedProvider === p.id;
                return (
                  <button
                    key={p.id}
                    type="button"
                    role="radio"
                    aria-checked={checked}
                    onClick={() => {
                      setSelectedProvider(p.id);
                      setAiError('');
                      if (isApiProviderReady(p.id)) {
                        void persistNow({ selectedProvider: p.id });
                      } else {
                        setSaveStatus({
                          text: 'Cole a chave de API abaixo para ativar este provider.',
                          tone: 'warn',
                        });
                        window.setTimeout(() => {
                          document.getElementById(`settings-${p.id}-key`)?.focus();
                        }, 30);
                      }
                    }}
                    className={`flex min-h-[62px] flex-col items-start gap-1 rounded-xl border px-3 py-2 text-left transition ${
                      checked
                        ? 'border-[#1e3a5f] bg-[#edf3fa] shadow-[0_0_0_2px_rgba(30,58,95,0.12)]'
                        : 'border-[#c5d1e0] bg-[#f8fafc] hover:border-slate-400'
                    }`}
                  >
                    <span
                      translate="no"
                      className={`text-[0.82rem] font-bold ${
                        checked ? 'text-[#1e3a5f]' : 'text-slate-900'
                      }`}
                    >
                      {p.short_label}
                    </span>
                    <span
                      className={`rounded-full border px-1.5 py-0.5 text-[0.67rem] font-bold ${
                        p.ready
                          ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
                          : 'border-amber-200 bg-amber-50 text-amber-700'
                      }`}
                    >
                      {p.api_key_configured ? 'Chave salva' : p.ready ? 'Compatível' : 'Sem chave'}
                    </span>
                  </button>
                );
              })}
            </div>

            {currentMeta && (
              <div className="mt-3 flex flex-col gap-3 rounded-xl border border-[#dbe3ee] bg-[#f8fafc] p-3.5">
                <p className="text-[0.76rem] text-slate-600">{currentMeta.description}</p>

                <div className="flex flex-col gap-1">
                  <label
                    htmlFor={`settings-${currentMeta.id}-model`}
                    className="text-[0.78rem] font-bold text-slate-800"
                  >
                    {currentMeta.id === 'agy'
                      ? 'Família do modelo (agy)'
                      : `Modelo (${currentMeta.short_label})`}
                  </label>
                  <input
                    type="text"
                    id={`settings-${currentMeta.id}-model`}
                    value={models[`${currentMeta.id}_model`]}
                    onChange={(e) => {
                      const val = e.target.value;
                      setModels((prev) => ({ ...prev, [`${currentMeta.id}_model`]: val }));
                      scheduleAutoSave(650);
                    }}
                    onBlur={() => void persistNow(undefined, true)}
                    placeholder={currentMeta.model_placeholder}
                    autoComplete="off"
                    className="w-full rounded-lg border border-[#c5d1e0] bg-white px-3 py-2 font-mono text-[0.82rem] text-slate-900 placeholder:font-sans placeholder:text-slate-400 focus:border-[#0284c7] focus:outline-none"
                  />
                  {currentMeta.id === 'agy' && (
                    <span className="text-[0.72rem] text-slate-500">
                      Informe só a família (ex: <code>gemini-4-neon</code>) ou deixe vazio para usar
                      o padrão do agy. O sufixo (<code>-low</code>, <code>-medium</code>,{' '}
                      <code>-high</code>) vem exclusivamente das opções de esforço abaixo.
                    </span>
                  )}
                </div>

                {currentMeta.id === 'openai_api' && (
                  <div className="flex flex-col gap-1">
                    <label
                      htmlFor="settings-openai-base-url"
                      className="text-[0.78rem] font-bold text-slate-800"
                    >
                      Base URL (OpenAI / OpenRouter / Ollama)
                    </label>
                    <input
                      type="text"
                      id="settings-openai-base-url"
                      value={openaiBaseUrl}
                      onChange={(e) => {
                        setOpenaiBaseUrl(e.target.value);
                        scheduleAutoSave(650);
                      }}
                      onBlur={() => void persistNow(undefined, true)}
                      placeholder="https://api.openai.com/v1"
                      autoComplete="off"
                      className="w-full rounded-lg border border-[#c5d1e0] bg-white px-3 py-2 font-mono text-[0.82rem] text-slate-900 focus:border-[#0284c7] focus:outline-none"
                    />
                    <span className="text-[0.72rem] text-slate-500">
                      Deixe o padrão para OpenAI oficial ou aponte para um endpoint compatível (ex:{' '}
                      <code>http://localhost:11434/v1</code>).
                    </span>
                  </div>
                )}

                {(currentMeta.id === 'gemini_api' ||
                  currentMeta.id === 'openai_api' ||
                  currentMeta.id === 'anthropic_api') && (
                  <div className="flex flex-col gap-1">
                    <div className="flex items-center justify-between gap-2">
                      <label
                        htmlFor={`settings-${currentMeta.id}-key`}
                        className="text-[0.78rem] font-bold text-slate-800"
                      >
                        Chave de API
                      </label>
                      <span
                        className={`rounded-full border px-2 py-0.5 text-[0.69rem] font-bold ${
                          prefs.api_keys[currentMeta.id].configured
                            ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
                            : 'border-amber-200 bg-amber-50 text-amber-700'
                        }`}
                      >
                        {prefs.api_keys[currentMeta.id].configured
                          ? `${
                              prefs.api_keys[currentMeta.id].source === 'ui'
                                ? 'Salva na UI'
                                : 'Via .env'
                            } (${prefs.api_keys[currentMeta.id].hint})`
                          : 'Não configurada'}
                      </span>
                    </div>
                    <input
                      type="password"
                      id={`settings-${currentMeta.id}-key`}
                      value={apiKeysDraft[currentMeta.id]}
                      onChange={(e) => {
                        const val = e.target.value;
                        const pid = currentMeta.id as 'gemini_api' | 'openai_api' | 'anthropic_api';
                        setApiKeysDraft((prev) => ({ ...prev, [pid]: val }));
                        scheduleAutoSave(450);
                      }}
                      onBlur={() => {
                        if (apiKeysDraft[currentMeta.id as 'gemini_api' | 'openai_api' | 'anthropic_api'].trim()) {
                          void persistNow(undefined, true);
                        }
                      }}
                      placeholder={
                        prefs.api_keys[currentMeta.id].configured
                          ? 'Deixe vazio para manter a chave atual'
                          : 'Cole sua chave de API aqui…'
                      }
                      autoComplete="new-password"
                      className="w-full rounded-lg border border-[#c5d1e0] bg-white px-3 py-2 text-[0.82rem] text-slate-900 placeholder:text-slate-400 focus:border-[#0284c7] focus:outline-none"
                    />
                    {prefs.api_keys[currentMeta.id].source === 'ui' && (
                      <button
                        type="button"
                        onClick={() =>
                          void persistNow({
                            clearKey: currentMeta.id as
                              | 'gemini_api'
                              | 'openai_api'
                              | 'anthropic_api',
                          })
                        }
                        className="mt-0.5 w-fit text-[0.74rem] font-semibold text-red-700 underline-offset-2 hover:underline"
                      >
                        Remover chave salva na interface
                      </button>
                    )}
                    <span className="text-[0.72rem] text-slate-500">
                      Salva apenas localmente em <code>preferences.json</code> (ignorado pelo Git)
                      ou via variável no <code>.env</code>.
                    </span>
                  </div>
                )}
              </div>
            )}

            {aiError && (
              <div
                role="alert"
                className="mt-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-[0.8rem] font-medium text-red-700"
              >
                {aiError}
              </div>
            )}
          </div>

          {/* 2. Pastas padrão */}
          <div className="flex flex-col gap-3 border-b border-slate-100 pb-4">
            <div className="flex flex-col gap-1">
              <div className="flex items-center justify-between gap-2">
                <label htmlFor="settings-profile-dir" className="text-[0.82rem] font-bold text-slate-800">
                  Pasta do currículo base (origem)
                </label>
                <span
                  className={`rounded-full border px-2 py-0.5 text-[0.7rem] font-bold ${
                    prefs.profile_valid
                      ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
                      : 'border-red-200 bg-red-50 text-red-700'
                  }`}
                >
                  {prefs.profile_valid ? 'Válida' : 'Arquivos ausentes'}
                </span>
              </div>
              <div className="flex gap-2">
                <input
                  type="text"
                  id="settings-profile-dir"
                  value={profileDir}
                  onChange={(e) => {
                    setProfileDir(e.target.value);
                    scheduleAutoSave(650);
                  }}
                  onBlur={() => void persistNow(undefined, true)}
                  placeholder="/home/usuario/Documentos/curriculo"
                  autoComplete="off"
                  className="min-w-0 flex-1 rounded-lg border border-[#c5d1e0] bg-[#f8fafc] px-3 py-2 font-mono text-[0.8rem] text-slate-900 focus:border-[#0284c7] focus:bg-white focus:outline-none"
                />
                <button
                  type="button"
                  onClick={() => void handlePickFolder('profile')}
                  disabled={pickingField !== null}
                  className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-[#c5d1e0] bg-white px-3 py-2 text-[0.78rem] font-bold text-slate-700 transition hover:bg-slate-50 disabled:opacity-50"
                >
                  {pickingField === 'profile' ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                  ) : (
                    <FolderOpen className="h-3.5 w-3.5" aria-hidden="true" />
                  )}
                  Escolher pasta…
                </button>
              </div>
              <span className="text-[0.72rem] text-slate-500">
                Pasta contendo <code>curriculo/pt-br.md</code>, <code>curriculo/en.md</code> e{' '}
                <code>experiencias/detalhes-e-metricas.md</code>.
              </span>
            </div>

            <div className="flex flex-col gap-1">
              <div className="flex items-center justify-between gap-2">
                <label htmlFor="settings-pdf-dir" className="text-[0.82rem] font-bold text-slate-800">
                  Pasta padrão para gerar PDFs (destino)
                </label>
                <span
                  className={`rounded-full border px-2 py-0.5 text-[0.7rem] font-bold ${
                    prefs.pdf_output_dir
                      ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
                      : 'border-amber-200 bg-amber-50 text-amber-700'
                  }`}
                >
                  {prefs.pdf_output_dir ? 'Configurada' : 'Não configurada'}
                </span>
              </div>
              <div className="flex gap-2">
                <input
                  type="text"
                  id="settings-pdf-dir"
                  value={pdfOutputDir}
                  onChange={(e) => {
                    setPdfOutputDir(e.target.value);
                    scheduleAutoSave(650);
                  }}
                  onBlur={() => void persistNow(undefined, true)}
                  placeholder="/home/usuario/Documentos/curriculos-pdf"
                  autoComplete="off"
                  className="min-w-0 flex-1 rounded-lg border border-[#c5d1e0] bg-[#f8fafc] px-3 py-2 font-mono text-[0.8rem] text-slate-900 focus:border-[#0284c7] focus:bg-white focus:outline-none"
                />
                <button
                  type="button"
                  onClick={() => void handlePickFolder('pdf')}
                  disabled={pickingField !== null}
                  className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-[#c5d1e0] bg-white px-3 py-2 text-[0.78rem] font-bold text-slate-700 transition hover:bg-slate-50 disabled:opacity-50"
                >
                  {pickingField === 'pdf' ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                  ) : (
                    <FolderOpen className="h-3.5 w-3.5" aria-hidden="true" />
                  )}
                  Escolher pasta…
                </button>
              </div>
              <span className="text-[0.72rem] text-slate-500">
                Os PDFs de currículo e cover letter gerados são salvos automaticamente nesta pasta.
              </span>
            </div>

            {folderError && (
              <div
                role="alert"
                className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-[0.8rem] font-medium text-red-700"
              >
                {folderError}
              </div>
            )}
          </div>

          {/* 3. Esforço por etapa */}
          <div className="flex flex-col gap-4">
            {!effortSupported && (
              <p className="text-[0.75rem] text-slate-500">
                O nível de esforço é usado nos CLIs locais (<code>agy</code>, <code>codex</code>,{' '}
                <code>claude</code>) e em modelos de raciocínio da OpenAI (<code>o3</code>/
                <code>o4</code>/<code>gpt-5</code>).
              </p>
            )}

            <div>
              <div className="mb-2 flex items-baseline justify-between gap-2">
                <span className="text-[0.85rem] font-bold text-slate-900">
                  1. Análise de Score da Vaga
                </span>
                <span translate="no" className="font-mono text-[0.74rem] text-slate-500">
                  {prefs.score_model}
                </span>
              </div>
              <div className="grid grid-cols-3 gap-2">
                {EFFORT_ITEMS.map((item) => {
                  const checked = scoreEffort === item.value;
                  return (
                    <button
                      key={item.value}
                      type="button"
                      role="radio"
                      aria-checked={checked}
                      onClick={() => {
                        setScoreEffort(item.value);
                        void persistNow({ scoreEffort: item.value });
                      }}
                      className={`flex flex-col items-center gap-0.5 rounded-xl border px-2 py-2.5 transition ${
                        checked
                          ? 'border-[#1e3a5f] bg-[#edf3fa] text-[#1e3a5f] shadow-[0_0_0_2px_rgba(30,58,95,0.12)]'
                          : 'border-[#c5d1e0] bg-[#f8fafc] text-slate-700 hover:border-slate-400'
                      }`}
                    >
                      <span className="text-[0.84rem] font-bold">{item.label}</span>
                      <span className="text-[0.7rem] text-slate-500">{item.scoreSub}</span>
                    </button>
                  );
                })}
              </div>
            </div>

            <div>
              <div className="mb-2 flex items-baseline justify-between gap-2">
                <span className="text-[0.85rem] font-bold text-slate-900">
                  2. Currículo + Cover Letter
                </span>
                <span translate="no" className="font-mono text-[0.74rem] text-slate-500">
                  {prefs.tailor_model}
                </span>
              </div>
              <div className="grid grid-cols-3 gap-2">
                {EFFORT_ITEMS.map((item) => {
                  const checked = tailorEffort === item.value;
                  return (
                    <button
                      key={item.value}
                      type="button"
                      role="radio"
                      aria-checked={checked}
                      onClick={() => {
                        setTailorEffort(item.value);
                        void persistNow({ tailorEffort: item.value });
                      }}
                      className={`flex flex-col items-center gap-0.5 rounded-xl border px-2 py-2.5 transition ${
                        checked
                          ? 'border-[#1e3a5f] bg-[#edf3fa] text-[#1e3a5f] shadow-[0_0_0_2px_rgba(30,58,95,0.12)]'
                          : 'border-[#c5d1e0] bg-[#f8fafc] text-slate-700 hover:border-slate-400'
                      }`}
                    >
                      <span className="text-[0.84rem] font-bold">{item.label}</span>
                      <span className="text-[0.7rem] text-slate-500">{item.tailorSub}</span>
                    </button>
                  );
                })}
              </div>
            </div>
          </div>

          {/* 4. Cota (somente quando agy está selecionado) */}
          {selectedProvider === 'agy' && (
            <div className="border-t border-slate-100 pt-4">
              <div className="mb-2.5 flex items-center justify-between gap-2">
                <span className="text-[0.85rem] font-bold text-slate-900">
                  Cota disponível na conta (<span translate="no">agy</span>)
                </span>
                <button
                  type="button"
                  onClick={() => onRefreshUsage(true)}
                  disabled={usageLoading}
                  className="inline-flex items-center gap-1 rounded-lg border border-[#c5d1e0] bg-white px-2.5 py-1 text-[0.74rem] font-semibold text-slate-700 transition hover:bg-slate-50 disabled:opacity-50"
                >
                  <RefreshCw
                    className={`h-3 w-3 ${usageLoading ? 'animate-spin' : ''}`}
                    aria-hidden="true"
                  />
                  {usageLoading ? 'Atualizando…' : 'Atualizar cota'}
                </button>
              </div>
              <div aria-live="polite" className="flex flex-col gap-3 text-[0.8rem] text-slate-600">
                {usageError ? (
                  <span>{usageError}</span>
                ) : usage?.groups?.length ? (
                  usage.groups.map((g) => (
                    <div
                      key={g.name}
                      className="rounded-xl border border-[#dbe3ee] bg-[#f8fafc] p-3"
                    >
                      <div translate="no" className="mb-2 text-[0.78rem] font-bold text-slate-800">
                        {g.name}
                      </div>
                      <div className="flex flex-col gap-2">
                        {g.buckets.map((b) => {
                          const reset = formatResetTime(b.reset_time);
                          return (
                            <div key={b.id || b.label}>
                              <div className="mb-1 flex items-center justify-between gap-2 text-[0.75rem]">
                                <span>
                                  {b.label}{' '}
                                  {reset && <span className="text-slate-400">({reset})</span>}
                                </span>
                                <strong className="tabular text-slate-800">
                                  {b.remaining_percent}%
                                </strong>
                              </div>
                              <div className="h-1.5 overflow-hidden rounded-full bg-slate-200">
                                <div
                                  className={`h-full rounded-full ${quotaFillClass(
                                    b.remaining_percent
                                  )}`}
                                  style={{ width: `${b.remaining_percent}%` }}
                                />
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  ))
                ) : (
                  <span>Carregando uso disponível…</span>
                )}
              </div>
            </div>
          )}

          {/* Rodapé minimalista só com status de auto-save (fecha por X, clique fora ou Esc) */}
          <div className="border-t border-slate-100 pt-3">
            <span role="status" aria-live="polite" className={`text-[0.78rem] ${statusToneClass}`}>
              {saveStatus.text}
            </span>
          </div>
        </form>
      )}
    </dialog>
  );
}
