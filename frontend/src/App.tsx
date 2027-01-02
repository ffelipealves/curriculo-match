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
import { BTN_PRIMARY_CLASS, PANEL_CLASS } from './components/ui';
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

function isSameRunSummary(a: RunSummary, b: RunSummary): boolean {
  return (
    a.run_id === b.run_id &&
    a.updated_at === b.updated_at &&
    a.status === b.status &&
    a.progress_percent === b.progress_percent &&
    a.progress_message === b.progress_message &&
    a.started_at === b.started_at &&
    a.error_message === b.error_message &&
    a.empresa === b.empresa &&
    a.cargo === b.cargo &&
    a.nota_geral === b.nota_geral &&
    a.veredito === b.veredito &&
    a.has_analysis === b.has_analysis &&
    a.has_resume === b.has_resume &&
    a.pdf_pages === b.pdf_pages &&
    a.application_status === b.application_status &&
    a.applied_at === b.applied_at &&
    a.application_updated_at === b.application_updated_at &&
    a.application_url === b.application_url &&
    a.application_notes === b.application_notes
  );
}

function detailToSummary(detail: RunDetail, existing?: RunSummary): RunSummary {
  return {
    run_id: detail.run_id,
    created_at: detail.created_at,
    updated_at: detail.updated_at,
    status: detail.status,
    is_busy: detail.is_busy,
    is_initial_loading: detail.is_initial_loading,
    has_analysis: detail.has_analysis,
    progress_percent: detail.progress_percent,
    progress_message: detail.progress_message,
    started_at: detail.started_at,
    error_message: detail.error_message,
    empresa:
      detail.analise?.empresa ??
      (detail.empresa_informada || existing?.empresa || (detail.is_busy ? 'Analisando...' : 'Pendente')),
    cargo: detail.analise?.cargo ?? (detail.label || existing?.cargo || ''),
    idioma_vaga: detail.analise?.idioma_vaga ?? existing?.idioma_vaga ?? '',
    nota_geral: detail.analise?.nota_geral ?? existing?.nota_geral ?? null,
    veredito: detail.analise?.veredito ?? existing?.veredito ?? null,
    has_resume: detail.has_resume,
    pdf_pages: detail.pdf_pages,
    application_status: detail.application_status,
    applied_at: detail.applied_at,
    application_updated_at: detail.application_updated_at,
    application_url: detail.application_url,
    application_notes: detail.application_notes,
  };
}

export function App() {
  const [initialRoute] = useState(parseRouteFromLocation);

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

  const prevRunsRef = useRef<Map<string, RunSummary>>(new Map());
  const selectedRunIdRef = useRef<string | null>(selectedRunId);
  selectedRunIdRef.current = selectedRunId;
  const fetchingRunsRef = useRef(false);
  const sseOpenRef = useRef(false);
  const lastFocusSyncRef = useRef(0);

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

  const applyStatusSnapshot = useCallback(
    (payload: StatusPayload) => {
      setServerClockOffsetMs(payload.now * 1000 - Date.now());
      setHasBusy(payload.has_busy);
      if (payload.min_job_chars) setMinJobChars(payload.min_job_chars);

      const prevMap = prevRunsRef.current;
      const nextMap = new Map<string, RunSummary>();
      const stableRuns: RunSummary[] = [];
      let shouldReloadDetail = false;
      const curSelected = selectedRunIdRef.current;

      for (const run of payload.runs) {
        const prev = prevMap.get(run.run_id);
        const stableRun = prev && isSameRunSummary(prev, run) ? prev : run;
        stableRuns.push(stableRun);
        nextMap.set(run.run_id, stableRun);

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
            prev.has_resume !== run.has_resume ||
            prev.application_status !== run.application_status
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
      setRuns((curr) => {
        if (
          curr.length === stableRuns.length &&
          curr.every((item, idx) => item === stableRuns[idx])
        ) {
          return curr;
        }
        return stableRuns;
      });
      if (shouldReloadDetail && curSelected) {
        void loadDetail(curSelected, true);
      }
    },
    [loadDetail, showToast]
  );

  const refreshRuns = useCallback(async () => {
    if (fetchingRunsRef.current) return;
    fetchingRunsRef.current = true;
    try {
      const payload = await fetchRuns();
      applyStatusSnapshot(payload);
    } catch {
      // ignora erro temporário de rede
    } finally {
      fetchingRunsRef.current = false;
    }
  }, [applyStatusSnapshot]);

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
        // SSE e fallback tentarão reconectar
      });

    return () => {
      active = false;
    };
  }, [applyStatusSnapshot, loadUsage]);

  // Conexão SSE (/api/events) com watchdog, reconexão automática e limpeza no unload
  useEffect(() => {
    let closed = false;
    let es: EventSource | null = null;
    let reconnectTimer: number | null = null;
    let hasConnectedOnce = false;
    let lastActivityAt = Date.now();

    const handleStatus = (ev: MessageEvent) => {
      sseOpenRef.current = true;
      lastActivityAt = Date.now();
      try {
        const data = JSON.parse(ev.data) as StatusPayload;
        applyStatusSnapshot(data);
      } catch {
        // ignora frame malformado
      }
    };

    const handlePing = () => {
      sseOpenRef.current = true;
      lastActivityAt = Date.now();
    };

    const closeSource = () => {
      sseOpenRef.current = false;
      if (es) {
        es.removeEventListener('status', handleStatus as EventListener);
        es.removeEventListener('ping', handlePing);
        es.close();
        es = null;
      }
    };

    const scheduleReconnect = () => {
      if (closed || reconnectTimer !== null) return;
      reconnectTimer = window.setTimeout(() => {
        reconnectTimer = null;
        if (!closed) connect();
      }, 2000);
    };

    const connect = () => {
      closeSource();
      const source = new EventSource('/api/events');
      es = source;
      lastActivityAt = Date.now();

      source.addEventListener('status', handleStatus as EventListener);
      source.addEventListener('ping', handlePing);
      source.onopen = () => {
        sseOpenRef.current = true;
        lastActivityAt = Date.now();
        if (hasConnectedOnce) {
          void refreshRuns();
        }
        hasConnectedOnce = true;
      };
      source.onerror = () => {
        sseOpenRef.current = false;
        void refreshRuns();
        if (source.readyState === EventSource.CLOSED) {
          closeSource();
          scheduleReconnect();
        }
      };
    };

    connect();

    // Watchdog: se o SSE ficar mudo por >35s (2 pings perdidos), reconecta e ressincroniza
    const watchdogId = window.setInterval(() => {
      if (closed) return;
      if (document.visibilityState === 'hidden') return;
      const silentMs = Date.now() - lastActivityAt;
      if (!es || es.readyState === EventSource.CLOSED || silentMs > 35000) {
        void refreshRuns();
        connect();
      }
    }, 15000);

    const handleVisibilityOrFocus = () => {
      if (document.visibilityState !== 'visible') return;
      const now = Date.now();
      if (now - lastFocusSyncRef.current < 500) return;
      lastFocusSyncRef.current = now;
      void refreshRuns();
      if (!es || es.readyState === EventSource.CLOSED) {
        connect();
      }
    };

    const handleBeforeUnload = () => {
      closeSource();
    };

    document.addEventListener('visibilitychange', handleVisibilityOrFocus);
    window.addEventListener('focus', handleVisibilityOrFocus);
    window.addEventListener('beforeunload', handleBeforeUnload);

    return () => {
      closed = true;
      window.clearInterval(watchdogId);
      if (reconnectTimer !== null) window.clearTimeout(reconnectTimer);
      document.removeEventListener('visibilitychange', handleVisibilityOrFocus);
      window.removeEventListener('focus', handleVisibilityOrFocus);
      window.removeEventListener('beforeunload', handleBeforeUnload);
      closeSource();
    };
  }, [applyStatusSnapshot, refreshRuns]);

  // Rede de segurança: pausa com a aba em segundo plano; consulta a cada 2s só se o SSE cair (ou 10s com SSE ativo)
  useEffect(() => {
    if (!hasBusy) return;
    let ticks = 0;
    const id = window.setInterval(() => {
      if (document.visibilityState === 'hidden') return;
      ticks += 1;
      if (!sseOpenRef.current || ticks % 5 === 0) {
        void refreshRuns();
      }
    }, 2000);
    return () => window.clearInterval(id);
  }, [hasBusy, refreshRuns]);

  useEffect(() => {
    if (!selectedRunId) {
      setSelectedDetail(null);
      setDetailError(null);
      return;
    }
    void loadDetail(selectedRunId, false);
  }, [selectedRunId, loadDetail]);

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

  const navigateHome = useCallback(() => {
    setCurrentView('home');
    setSelectedRunId(null);
    setActiveTab('score');
    if (window.location.pathname !== '/') {
      window.history.pushState({}, '', '/');
    }
  }, []);

  const navigateApplications = useCallback(() => {
    setCurrentView('applications');
    setSelectedRunId(null);
    setActiveTab('score');
    if (window.location.pathname !== '/candidaturas') {
      window.history.pushState({}, '', '/candidaturas');
    }
  }, []);

  const navigateToRun = useCallback((runId: string, tab: TabId = 'score') => {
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
  }, []);

  const handleSelectRun = useCallback(
    (id: string) => navigateToRun(id, 'score'),
    [navigateToRun]
  );

  const handleOpenSettings = useCallback(() => setSettingsOpen(true), []);
  const handleRefreshUsage = useCallback(() => void loadUsage(true), [loadUsage]);

  const handleRunUpdated = useCallback((updated: RunDetail) => {
    setSelectedDetail(updated);
    setRuns((prev) => {
      let found = false;
      const next = prev.map((r) => {
        if (r.run_id !== updated.run_id) return r;
        found = true;
        const summary = detailToSummary(updated, r);
        prevRunsRef.current.set(updated.run_id, summary);
        return summary;
      });
      if (!found) {
        const summary = detailToSummary(updated);
        prevRunsRef.current.set(updated.run_id, summary);
        const withAdded = [summary, ...next];
        setHasBusy(withAdded.some((item) => item.is_busy));
        return withAdded;
      }
      setHasBusy(next.some((item) => item.is_busy));
      return next;
    });
  }, []);

  const handleApplicationUpdated = useCallback(
    (runId: string, nextStatus: ApplicationStatus, appliedAt: string | null) => {
      setRuns((prev) =>
        prev.map((r) => {
          if (r.run_id !== runId) return r;
          const updated = { ...r, application_status: nextStatus, applied_at: appliedAt };
          prevRunsRef.current.set(runId, updated);
          return updated;
        })
      );
      setSelectedDetail((curr) =>
        curr && curr.run_id === runId
          ? { ...curr, application_status: nextStatus, applied_at: appliedAt }
          : curr
      );
    },
    []
  );

  const handleTabChange = useCallback((tab: TabId) => {
    setActiveTab(tab);
    const curId = selectedRunIdRef.current;
    if (!curId) return;
    const target =
      tab === 'score'
        ? `/runs/${encodeURIComponent(curId)}`
        : `/runs/${encodeURIComponent(curId)}?tab=${tab}`;
    window.history.replaceState({}, '', target);
  }, []);

  const handleJobQueued = useCallback((newRun: RunSummary) => {
    setRuns((prev) => {
      if (prev.some((r) => r.run_id === newRun.run_id)) return prev;
      return [newRun, ...prev];
    });
    if (!prevRunsRef.current.has(newRun.run_id)) {
      prevRunsRef.current.set(newRun.run_id, newRun);
    }
    setHasBusy(true);
  }, []);

  const handleConfirmDelete = useCallback(
    async (run: RunDetail) => {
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
    },
    [navigateHome, showToast]
  );

  return (
    <>
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded-lg focus:bg-ink focus:px-3.5 focus:py-2 focus:text-sm focus:font-bold focus:text-ground"
      >
        Pular para o conteúdo principal
      </a>

      {toast ? (
        <div
          role="status"
          aria-live="polite"
          className={`fixed bottom-5 right-5 z-50 max-w-md rounded-xl border px-4 py-3 text-[0.86rem] font-semibold shadow-[0_12px_32px_rgba(42,43,46,0.22)] ${
            toast.isError
              ? 'border-danger-fill bg-danger text-white'
              : 'border-ink bg-ink text-ground'
          }`}
        >
          {toast.message}
        </div>
      ) : null}

      <div className="grid min-h-screen grid-cols-1 bg-ground lg:grid-cols-[312px_minmax(0,1fr)]">
        <Sidebar
          runs={runs}
          hasBusy={hasBusy}
          currentView={currentView}
          selectedRunId={selectedRunId}
          prefs={prefs}
          usage={usage}
          usageError={usageError}
          usageLoading={usageLoading}
          onSelectRun={handleSelectRun}
          onNavigateHome={navigateHome}
          onNavigateApplications={navigateApplications}
          onOpenSettings={handleOpenSettings}
          onRefreshUsage={handleRefreshUsage}
        />

        <main id="main-content" className="mx-auto w-full max-w-5xl p-5 sm:p-8 lg:px-10">
          {currentView === 'applications' ? (
            <ApplicationsView
              runs={runs}
              onSelectRun={handleSelectRun}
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
            <div className={`${PANEL_CLASS} flex items-center justify-center gap-2.5 py-20 text-muted`}>
              <Loader2 className="h-5 w-5 animate-spin text-brand" aria-hidden="true" />
              <span className="text-[0.92rem] font-semibold text-ink">Carregando análise…</span>
            </div>
          ) : detailError ? (
            <div className="rounded-xl border border-danger-border bg-surface p-6 shadow-[0_1px_2px_rgba(42,43,46,0.04)]">
              <p className="text-[0.95rem] font-semibold text-danger">{detailError}</p>
              <button
                type="button"
                onClick={navigateHome}
                className={`mt-4 ${BTN_PRIMARY_CLASS}`}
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
              onRunUpdated={handleRunUpdated}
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
