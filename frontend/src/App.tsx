import { useCallback, useEffect, useRef, useState } from 'react';
import { Loader2 } from 'lucide-react';
import {
  deleteRun,
  fetchPreferences,
  fetchRunDetail,
  fetchRuns,
  fetchUsage,
} from './api';
import { ApplicationsView } from './components/ApplicationsView';
import { DeleteModal } from './components/DeleteModal';
import { FolderSetupModal } from './components/FolderSetupModal';
import { NewAnalysisView } from './components/NewAnalysisView';
import { RunDetailView } from './components/RunDetailView';
import { SettingsModal } from './components/SettingsModal';
import { Sidebar } from './components/Sidebar';
import type {
  ApplicationStatus,
  PreferencesData,
  RunDetail,
  RunSummary,
  StatusPayload,
  TabId,
  UsageData,
} from './types';

const VALID_TABS: TabId[] = ['score', 'gaps', 'curriculo', 'cover', 'vaga'];

type AppView = 'home' | 'applications' | 'run';

function parseRouteFromLocation(): { view: AppView; runId: string | null; tab: TabId } {
  const path = window.location.pathname;
  if (path === '/candidaturas' || path === '/candidaturas/') {
    return { view: 'applications', runId: null, tab: 'score' };
  }
  const match = path.match(/^\/runs\/([^/]+)\/?$/);
  const runId = match ? decodeURIComponent(match[1]) : null;
  const params = new URLSearchParams(window.location.search);
  const rawTab = params.get('tab') as TabId | null;
  const tab: TabId = rawTab && VALID_TABS.includes(rawTab) ? rawTab : 'score';
  return { view: runId ? 'run' : 'home', runId, tab };
}

export function App() {
  const initialRoute = parseRouteFromLocation();

  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [hasBusy, setHasBusy] = useState(false);
  const [minJobChars, setMinJobChars] = useState(100);
  const [serverClockOffsetMs, setServerClockOffsetMs] = useState(0);

  const [currentView, setCurrentView] = useState<AppView>(initialRoute.view);
  const [selectedRunId, setSelectedRunId] = useState<string | null>(initialRoute.runId);
  const [activeTab, setActiveTab] = useState<TabId>(initialRoute.tab);
  const [selectedDetail, setSelectedDetail] = useState<RunDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);

  const [prefs, setPrefs] = useState<PreferencesData | null>(null);
  const [usage, setUsage] = useState<UsageData | null>(null);
  const [usageError, setUsageError] = useState<string | null>(null);
  const [usageLoading, setUsageLoading] = useState(false);

  const [settingsOpen, setSettingsOpen] = useState(false);
  const [folderSetupOpen, setFolderSetupOpen] = useState(false);
  const pendingFolderActionRef = useRef<(() => void) | null>(null);
  const [runToDelete, setRunToDelete] = useState<RunDetail | null>(null);

  const [toast, setToast] = useState<{ message: string; isError: boolean } | null>(null);
  const toastTimerRef = useRef<number | null>(null);

  // Rastreia estado anterior dos runs para disparar toasts e recarregar detalhe quando SSE atualizar
  const prevRunsRef = useRef<Map<string, RunSummary>>(new Map());
  const selectedRunIdRef = useRef<string | null>(selectedRunId);
  selectedRunIdRef.current = selectedRunId;

  const showToast = useCallback((message: string, isError = false) => {
    setToast({ message, isError });
    if (toastTimerRef.current !== null) {
      window.clearTimeout(toastTimerRef.current);
    }
    toastTimerRef.current = window.setTimeout(() => setToast(null), 3600);
  }, []);

  const loadUsage = useCallback(
    async (forceRefresh = false) => {
      setUsageLoading(true);
      try {
        const data = await fetchUsage(forceRefresh);
        setUsage(data);
        setUsageError(null);
        if (forceRefresh) showToast('Cota dos modelos atualizada.');
      } catch (err) {
        setUsageError(err instanceof Error ? err.message : 'Cota indisponível.');
      } finally {
        setUsageLoading(false);
      }
    },
    [showToast]
  );

  const loadDetail = useCallback(async (runId: string, silent = false) => {
    if (!silent) {
      setDetailLoading(true);
      setDetailError(null);
    }
    try {
      const data = await fetchRunDetail(runId);
      setServerClockOffsetMs(data.now * 1000 - Date.now());
      setSelectedDetail(data.run);
      setDetailError(null);
    } catch (err) {
      if (!silent) {
        setSelectedDetail(null);
        setDetailError(
          err instanceof Error
            ? err.message
            : 'Esta análise não foi encontrada (pode ter sido excluída).'
        );
      }
    } finally {
      if (!silent) setDetailLoading(false);
    }
  }, []);

  // Aplica snapshot de status vindo de SSE (ou fetch inicial)
  const applyStatusSnapshot = useCallback(
    (payload: StatusPayload) => {
      setServerClockOffsetMs(payload.now * 1000 - Date.now());
      setHasBusy(payload.has_busy);
      if (payload.min_job_chars) setMinJobChars(payload.min_job_chars);
      setRuns(payload.runs);

      const prevMap = prevRunsRef.current;
      const nextMap = new Map<string, RunSummary>();
      let shouldReloadDetail = false;
      const curSelected = selectedRunIdRef.current;

      for (const run of payload.runs) {
        nextMap.set(run.run_id, run);
        const prev = prevMap.get(run.run_id);

        const wasAnalyzing =
          prev && (prev.status === 'queued' || prev.status === 'analyzing');
        if (wasAnalyzing && run.status === 'ready') {
          showToast(`Análise concluída: ${run.empresa} (${run.nota_geral}/100)`);
        } else if (wasAnalyzing && run.status === 'error') {
          showToast(`Erro ao analisar ${run.cargo}. Clique na lateral para ver.`, true);
        }

        if (curSelected && run.run_id === curSelected) {
          if (
            !prev ||
            prev.status !== run.status ||
            prev.updated_at !== run.updated_at ||
            prev.has_resume !== run.has_resume
          ) {
            shouldReloadDetail = true;
          } else if (
            prev.progress_percent !== run.progress_percent ||
            prev.progress_message !== run.progress_message
          ) {
            setSelectedDetail((curr) =>
              curr && curr.run_id === run.run_id
                ? {
                    ...curr,
                    status: run.status,
                    is_busy: run.is_busy,
                    progress_percent: run.progress_percent,
                    progress_message: run.progress_message,
                    started_at: run.started_at,
                  }
                : curr
            );
          }
        }
      }

      prevRunsRef.current = nextMap;
      if (shouldReloadDetail && curSelected) {
        void loadDetail(curSelected, true);
      }
    },
    [loadDetail, showToast]
  );

  // Carregamento inicial de preferências + cota + runs
  useEffect(() => {
    let active = true;
    void fetchPreferences()
      .then((p) => {
        if (!active) return;
        setPrefs(p);
        if (p.supports_usage) void loadUsage(false);
      })
      .catch(() => {
        // fallback silencioso
      });

    void fetchRuns()
      .then((payload) => {
        if (active) applyStatusSnapshot(payload);
      })
      .catch(() => {
        // SSE tentará reconectar
      });

    return () => {
      active = false;
    };
  }, [applyStatusSnapshot, loadUsage]);

  // Conexão SSE (/api/events) com fallback automático para EventSource
  useEffect(() => {
    const es = new EventSource('/api/events');
    const handleStatus = (ev: MessageEvent) => {
      try {
        const data = JSON.parse(ev.data) as StatusPayload;
        applyStatusSnapshot(data);
      } catch {
        // ignora frame malformado
      }
    };
    es.addEventListener('status', handleStatus as EventListener);
    return () => {
      es.removeEventListener('status', handleStatus as EventListener);
      es.close();
    };
  }, [applyStatusSnapshot]);

  // Carrega detalhe quando o run selecionado muda
  useEffect(() => {
    if (!selectedRunId) {
      setSelectedDetail(null);
      setDetailError(null);
      return;
    }
    void loadDetail(selectedRunId, false);
  }, [selectedRunId, loadDetail]);

  // Sincroniza botões Voltar / Avançar do navegador
  useEffect(() => {
    const onPopState = () => {
      const next = parseRouteFromLocation();
      setCurrentView(next.view);
      setSelectedRunId(next.runId);
      setActiveTab(next.tab);
    };
    window.addEventListener('popstate', onPopState);
    return () => window.removeEventListener('popstate', onPopState);
  }, []);

  function navigateHome() {
    setCurrentView('home');
    setSelectedRunId(null);
    setActiveTab('score');
    if (window.location.pathname !== '/') {
      window.history.pushState({}, '', '/');
    }
  }

  function navigateApplications() {
    setCurrentView('applications');
    setSelectedRunId(null);
    setActiveTab('score');
    if (window.location.pathname !== '/candidaturas') {
      window.history.pushState({}, '', '/candidaturas');
    }
  }

  function navigateToRun(runId: string, tab: TabId = 'score') {
    setCurrentView('run');
    setSelectedRunId(runId);
    setActiveTab(tab);
    const target =
      tab === 'score'
        ? `/runs/${encodeURIComponent(runId)}`
        : `/runs/${encodeURIComponent(runId)}?tab=${tab}`;
    if (window.location.pathname + window.location.search !== target) {
      window.history.pushState({}, '', target);
    }
  }

  function handleApplicationUpdated(
    runId: string,
    nextStatus: ApplicationStatus,
    appliedAt: string | null
  ) {
    setRuns((prev) =>
      prev.map((r) =>
        r.run_id === runId
          ? { ...r, application_status: nextStatus, applied_at: appliedAt }
          : r
      )
    );
  }

  function handleTabChange(tab: TabId) {
    setActiveTab(tab);
    if (!selectedRunId) return;
    const target =
      tab === 'score'
        ? `/runs/${encodeURIComponent(selectedRunId)}`
        : `/runs/${encodeURIComponent(selectedRunId)}?tab=${tab}`;
    window.history.replaceState({}, '', target);
  }

  function handleJobQueued(newRun: RunSummary) {
    setRuns((prev) => {
      if (prev.some((r) => r.run_id === newRun.run_id)) return prev;
      return [newRun, ...prev];
    });
    if (!prevRunsRef.current.has(newRun.run_id)) {
      prevRunsRef.current.set(newRun.run_id, newRun);
    }
    setHasBusy(true);
  }

  async function handleConfirmDelete(run: RunDetail) {
    try {
      await deleteRun(run.run_id);
      setRunToDelete(null);
      setRuns((prev) => prev.filter((r) => r.run_id !== run.run_id));
      prevRunsRef.current.delete(run.run_id);
      navigateHome();
      showToast('Análise excluída.');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Erro ao excluir vaga.', true);
    }
  }

  return (
    <>
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded-lg focus:bg-[#1e3a5f] focus:px-3.5 focus:py-2 focus:text-sm focus:font-semibold focus:text-white"
      >
        Pular para o conteúdo principal
      </a>

      {/* Toast flutuante */}
      {toast && (
        <div
          role="status"
          aria-live="polite"
          className={`fixed bottom-5 right-5 z-50 max-w-md rounded-xl px-4 py-3 text-[0.86rem] font-semibold text-white shadow-lg ${
            toast.isError ? 'bg-red-700' : 'bg-[#1e3a5f]'
          }`}
        >
          {toast.message}
        </div>
      )}

      <div className="grid min-h-screen grid-cols-1 lg:grid-cols-[312px_minmax(0,1fr)]">
        <Sidebar
          runs={runs}
          hasBusy={hasBusy}
          currentView={currentView}
          selectedRunId={selectedRunId}
          prefs={prefs}
          usage={usage}
          usageError={usageError}
          usageLoading={usageLoading}
          onSelectRun={(id) => navigateToRun(id, 'score')}
          onNavigateHome={navigateHome}
          onNavigateApplications={navigateApplications}
          onOpenSettings={() => setSettingsOpen(true)}
          onRefreshUsage={() => void loadUsage(true)}
        />

        <main id="main-content" className="mx-auto w-full max-w-5xl p-5 sm:p-8">
          {currentView === 'applications' ? (
            <ApplicationsView
              runs={runs}
              onSelectRun={(id) => navigateToRun(id, 'score')}
              onNavigateHome={navigateHome}
              onApplicationUpdated={handleApplicationUpdated}
              onToast={showToast}
            />
          ) : !selectedRunId ? (
            <NewAnalysisView
              minJobChars={minJobChars}
              onJobQueued={handleJobQueued}
              onToast={showToast}
            />
          ) : detailLoading && !selectedDetail ? (
            <div className="flex items-center justify-center gap-2.5 rounded-2xl border border-[#dbe3ee] bg-white py-20 text-slate-600 shadow-xs">
              <Loader2 className="h-5 w-5 animate-spin text-[#1e3a5f]" aria-hidden="true" />
              <span className="text-[0.92rem] font-semibold">Carregando análise…</span>
            </div>
          ) : detailError ? (
            <div className="rounded-2xl border border-red-200 bg-white p-6 shadow-xs">
              <p className="text-[0.95rem] font-semibold text-red-700">{detailError}</p>
              <button
                type="button"
                onClick={navigateHome}
                className="mt-4 rounded-xl bg-[#1e3a5f] px-4 py-2 text-[0.86rem] font-bold text-white transition hover:bg-[#152b47]"
              >
                Voltar para Nova Análise
              </button>
            </div>
          ) : selectedDetail ? (
            <RunDetailView
              run={selectedDetail}
              serverClockOffsetMs={serverClockOffsetMs}
              minJobChars={minJobChars}
              activeTab={activeTab}
              foldersReady={Boolean(prefs?.folders_ready)}
              onTabChange={handleTabChange}
              onRunUpdated={(updated) => setSelectedDetail(updated)}
              onRequestDelete={(run) => setRunToDelete(run)}
              onRequireFolders={(action) => {
                pendingFolderActionRef.current = action;
                setFolderSetupOpen(true);
              }}
              onToast={showToast}
            />
          ) : null}
        </main>
      </div>

      <SettingsModal
        open={settingsOpen}
        prefs={prefs}
        usage={usage}
        usageError={usageError}
        usageLoading={usageLoading}
        onClose={() => setSettingsOpen(false)}
        onPreferencesSaved={(next) => {
          const switchedToAgy = next.supports_usage && !prefs?.supports_usage;
          setPrefs(next);
          if (switchedToAgy) void loadUsage(false);
        }}
        onRefreshUsage={(force) => void loadUsage(Boolean(force))}
        onToast={showToast}
      />

      <FolderSetupModal
        open={folderSetupOpen}
        prefs={prefs}
        onClose={() => {
          pendingFolderActionRef.current = null;
          setFolderSetupOpen(false);
        }}
        onSaved={(next) => {
          setPrefs(next);
          setFolderSetupOpen(false);
          showToast('Pastas padrão configuradas! Iniciando geração…');
          const action = pendingFolderActionRef.current;
          pendingFolderActionRef.current = null;
          if (action) action();
        }}
        onToast={showToast}
      />

      <DeleteModal
        run={runToDelete}
        onClose={() => setRunToDelete(null)}
        onConfirm={handleConfirmDelete}
      />
    </>
  );
}
