import { useMemo, useState } from 'react';
import { Briefcase, Loader2, PlusCircle, RefreshCw, Search, Settings } from 'lucide-react';
import {
  APPLICATION_STATUS_META,
  type PreferencesData,
  type RunSummary,
  type UsageData,
} from '../types';

interface SidebarProps {
  runs: RunSummary[];
  hasBusy: boolean;
  currentView: 'home' | 'applications' | 'run';
  selectedRunId: string | null;
  prefs: PreferencesData | null;
  usage: UsageData | null;
  usageError: string | null;
  usageLoading: boolean;
  onSelectRun: (runId: string) => void;
  onNavigateHome: () => void;
  onNavigateApplications: () => void;
  onOpenSettings: () => void;
  onRefreshUsage: () => void;
}

function cap(s: string): string {
  return s ? s.charAt(0).toUpperCase() + s.slice(1) : '';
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

function RunBadge({ run }: { run: RunSummary }) {
  if (run.status === 'queued') {
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-slate-200 bg-slate-100 px-2 py-0.5 text-[11px] font-bold text-slate-600">
        <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" />
        Fila
      </span>
    );
  }
  if (run.status === 'analyzing') {
    return (
      <span className="tabular inline-flex items-center gap-1 rounded-full border border-blue-200 bg-blue-50 px-2 py-0.5 text-[11px] font-bold text-blue-700">
        <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" />
        {run.progress_percent}%
      </span>
    );
  }
  if (run.status === 'generating') {
    return (
      <span className="tabular inline-flex items-center gap-1 rounded-full border border-blue-200 bg-blue-50 px-2 py-0.5 text-[11px] font-bold text-blue-700">
        <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" />
        PDF {run.progress_percent}%
      </span>
    );
  }
  if (run.status === 'error') {
    return (
      <span className="inline-flex items-center rounded-full border border-red-200 bg-red-50 px-2 py-0.5 text-[11px] font-bold text-red-700">
        Erro
      </span>
    );
  }
  if (run.nota_geral !== null) {
    const tone =
      run.veredito === 'forte'
        ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
        : run.veredito === 'medio'
          ? 'border-amber-200 bg-amber-50 text-amber-700'
          : 'border-red-200 bg-red-50 text-red-700';
    return (
      <span
        className={`tabular inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-bold ${tone}`}
      >
        {run.nota_geral}
      </span>
    );
  }
  return null;
}

export function Sidebar({
  runs,
  hasBusy,
  currentView,
  selectedRunId,
  prefs,
  usage,
  usageError,
  usageLoading,
  onSelectRun,
  onNavigateHome,
  onNavigateApplications,
  onOpenSettings,
  onRefreshUsage,
}: SidebarProps) {
  const [search, setSearch] = useState('');
  const [onlyStrong, setOnlyStrong] = useState(false);

  const activeApplicationsCount = useMemo(
    () => runs.filter((r) => r.application_status !== 'salva').length,
    [runs]
  );

  const filteredRuns = useMemo(() => {
    const q = search.trim().toLowerCase();
    return runs.filter((item) => {
      const hay = `${item.cargo} ${item.empresa}`.toLowerCase();
      const matchesQuery = !q || hay.includes(q);
      const matchesStrong = !onlyStrong || (item.nota_geral !== null && item.nota_geral >= 75);
      return matchesQuery && matchesStrong;
    });
  }, [runs, search, onlyStrong]);

  const primaryUsageGroup = useMemo(() => {
    if (!usage?.groups?.length) return null;
    return (
      usage.groups.find((g) => g.name.toLowerCase().includes('gemini')) || usage.groups[0]
    );
  }, [usage]);

  const quotaTitle = useMemo(() => {
    if (!prefs) return 'IA ativa';
    if (!prefs.supports_usage) return `IA ativa: ${prefs.ai_provider_short}`;
    if (primaryUsageGroup) {
      const shortName = primaryUsageGroup.name.toLowerCase().includes('gemini')
        ? 'Gemini'
        : primaryUsageGroup.name;
      return `Cota ${shortName}`;
    }
    return 'Uso disponível (Gemini)';
  }, [prefs, primaryUsageGroup]);

  return (
    <aside
      aria-label="Histórico de vagas"
      className="flex flex-col gap-3.5 border-b border-[#dbe3ee] bg-white px-4 pb-4 pt-5 lg:sticky lg:top-0 lg:h-screen lg:border-b-0 lg:border-r"
    >
      <div className="flex items-center border-b border-slate-100 pb-3">
        <a
          href="/"
          onClick={(e) => {
            e.preventDefault();
            onNavigateHome();
          }}
          title="Voltar para Nova Análise"
          translate="no"
          className="inline-flex items-center gap-2.5 rounded-lg px-1 py-0.5 text-[#1e3a5f] transition hover:bg-[#edf3fa]"
        >
          <img
            src="/static/logo.png"
            alt=""
            width={32}
            height={32}
            className="h-8 w-8 rounded-lg object-contain"
          />
          <span className="flex flex-col leading-tight">
            <span className="text-[1.02rem] font-extrabold tracking-tight text-[#1e3a5f]">
              Currículo Match
            </span>
            <span className="text-[0.72rem] font-medium text-slate-500">
              Score &amp; Currículo ATS
            </span>
          </span>
        </a>
      </div>

      {/* Navegação principal: Nova Análise vs Candidaturas */}
      <nav aria-label="Navegação principal" className="grid grid-cols-2 gap-1.5">
        <a
          href="/"
          onClick={(e) => {
            e.preventDefault();
            onNavigateHome();
          }}
          className={`inline-flex items-center justify-center gap-1.5 rounded-xl border px-2.5 py-2 text-[0.78rem] font-bold transition ${
            currentView === 'home'
              ? 'border-[#1e3a5f] bg-[#1e3a5f] text-white shadow-xs'
              : 'border-[#dbe3ee] bg-[#f8fafc] text-slate-700 hover:border-[#c5d1e0] hover:bg-slate-100'
          }`}
        >
          <PlusCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>Nova Análise</span>
        </a>
        <a
          href="/candidaturas"
          onClick={(e) => {
            e.preventDefault();
            onNavigateApplications();
          }}
          className={`inline-flex items-center justify-center gap-1.5 rounded-xl border px-2.5 py-2 text-[0.78rem] font-bold transition ${
            currentView === 'applications'
              ? 'border-[#1e3a5f] bg-[#1e3a5f] text-white shadow-xs'
              : 'border-[#dbe3ee] bg-[#f8fafc] text-slate-700 hover:border-[#c5d1e0] hover:bg-slate-100'
          }`}
        >
          <Briefcase className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>Candidaturas</span>
          {activeApplicationsCount > 0 && (
            <span
              className={`tabular rounded-full px-1.5 py-0.5 text-[10px] font-extrabold leading-none ${
                currentView === 'applications'
                  ? 'bg-white/20 text-white'
                  : 'bg-[#edf3fa] text-[#1e3a5f]'
              }`}
            >
              {activeApplicationsCount}
            </span>
          )}
        </a>
      </nav>

      <div className="flex items-center justify-between gap-2 text-[0.76rem] font-bold text-slate-600">
        <span>
          Vagas analisadas (<span className="tabular">{runs.length}</span>)
        </span>
        {hasBusy && (
          <span className="inline-flex items-center gap-1 rounded-full border border-blue-200 bg-blue-50 px-2 py-0.5 text-[11px] font-bold text-blue-700">
            <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" />
            Em andamento
          </span>
        )}
      </div>

      <div className="flex items-center gap-1.5">
        <div className="relative flex-1">
          <Search
            className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400"
            aria-hidden="true"
          />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filtrar empresa ou cargo…"
            aria-label="Filtrar vagas por empresa ou cargo"
            autoComplete="off"
            className="w-full rounded-lg border border-[#c5d1e0] bg-[#f8fafc] py-1.5 pl-8 pr-2.5 text-[0.8rem] text-slate-900 placeholder:text-slate-400 focus:border-[#0284c7] focus:bg-white focus:outline-none"
          />
        </div>
        <button
          type="button"
          onClick={() => setOnlyStrong((v) => !v)}
          aria-pressed={onlyStrong}
          title="Mostrar apenas vagas com score 75 ou maior"
          className={`tabular shrink-0 rounded-lg border px-2.5 py-1.5 text-[0.75rem] font-bold transition ${
            onlyStrong
              ? 'border-[#1e3a5f] bg-[#1e3a5f] text-white'
              : 'border-[#c5d1e0] bg-[#f8fafc] text-slate-600 hover:bg-slate-100'
          }`}
        >
          ≥ 75
        </button>
      </div>

      <div className="flex flex-1 flex-col gap-1.5 overflow-y-auto pr-0.5">
        {runs.length === 0 ? (
          <div className="rounded-xl border border-dashed border-[#c5d1e0] bg-[#f8fafc] px-3.5 py-5 text-center text-[0.82rem] leading-relaxed text-slate-500">
            Cole sua primeira vaga ao lado para começar a acompanhar o histórico aqui.
          </div>
        ) : filteredRuns.length === 0 ? (
          <div className="rounded-xl border border-dashed border-[#c5d1e0] bg-[#f8fafc] px-3.5 py-5 text-center text-[0.82rem] leading-relaxed text-slate-500">
            Nenhuma vaga encontrada com esse filtro.
          </div>
        ) : (
          filteredRuns.map((item) => {
            const isSelected = selectedRunId === item.run_id;
            const locked = item.is_initial_loading;
            return (
              <a
                key={item.run_id}
                href={locked ? '#' : `/runs/${item.run_id}`}
                aria-disabled={locked ? 'true' : undefined}
                tabIndex={locked ? -1 : undefined}
                title={locked ? 'Aguardando conclusão da análise…' : item.cargo}
                onClick={(e) => {
                  e.preventDefault();
                  if (!locked) onSelectRun(item.run_id);
                }}
                className={`group flex flex-col gap-1 rounded-xl border px-3 py-2.5 transition ${
                  locked
                    ? 'cursor-not-allowed border-[#dbe3ee] bg-[#f8fafc] opacity-80'
                    : isSelected
                      ? 'border-[#1e3a5f] bg-[#edf3fa] shadow-[0_0_0_1px_rgba(30,58,95,0.12)]'
                      : 'border-transparent bg-white hover:border-[#dbe3ee] hover:bg-[#f8fafc]'
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <span className="truncate text-[0.84rem] font-bold text-slate-900">
                    {item.cargo}
                  </span>
                  <span className="shrink-0">
                    <RunBadge run={item} />
                  </span>
                </div>
                <div className="flex items-center justify-between gap-2 text-[0.74rem] text-slate-500">
                  <span className="truncate font-medium">{item.empresa}</span>
                  <span className="inline-flex shrink-0 items-center gap-1 font-semibold uppercase tracking-wide text-slate-500">
                    {item.application_status !== 'salva' && (
                      <span
                        className={`rounded-full border px-1.5 py-0.5 text-[10px] font-bold normal-case tracking-normal ${
                          APPLICATION_STATUS_META[item.application_status].badgeClass
                        }`}
                      >
                        {APPLICATION_STATUS_META[item.application_status].shortLabel}
                      </span>
                    )}
                    {item.has_resume && (
                      <span className="rounded bg-[#edf3fa] px-1.5 py-0.5 text-[10px] font-bold text-[#1e3a5f]">
                        PDF
                      </span>
                    )}
                    {item.idioma_vaga}
                  </span>
                </div>
                {locked && (
                  <div className="mt-1 h-1.5 w-full overflow-hidden rounded-full bg-slate-200">
                    <div
                      className="h-full rounded-full bg-[#0284c7] transition-all duration-300"
                      style={{ width: `${Math.max(5, item.progress_percent)}%` }}
                    />
                  </div>
                )}
              </a>
            );
          })
        )}
      </div>

      <div className="mt-auto flex flex-col gap-2 border-t border-slate-100 pt-3">
        <div className="rounded-xl border border-[#dbe3ee] bg-[#f8fafc] px-3 py-2.5">
          <div className="mb-1.5 flex items-center justify-between gap-2 text-[0.74rem] font-bold text-slate-700">
            <span className="truncate">{quotaTitle}</span>
            {prefs?.supports_usage && (
              <button
                type="button"
                onClick={onRefreshUsage}
                disabled={usageLoading}
                aria-label="Atualizar cota disponível"
                title="Atualizar cota"
                className="inline-flex h-6 w-6 items-center justify-center rounded-md text-slate-500 transition hover:bg-slate-200/70 hover:text-slate-900 disabled:opacity-50"
              >
                <RefreshCw
                  className={`h-3.5 w-3.5 ${usageLoading ? 'animate-spin' : ''}`}
                  aria-hidden="true"
                />
              </button>
            )}
          </div>
          <div className="text-[0.74rem] text-slate-600">
            {!prefs ? (
              <span>Carregando…</span>
            ) : !prefs.supports_usage ? (
              <div className="truncate">
                <span translate="no" className="font-semibold text-slate-800">
                  {prefs.score_model}
                </span>{' '}
                · {prefs.ai_provider_kind === 'cli' ? 'CLI local' : 'API direta'}
              </div>
            ) : usageError ? (
              <span>Cota indisponível no momento.</span>
            ) : primaryUsageGroup ? (
              <div className="flex flex-col gap-1.5">
                {primaryUsageGroup.buckets.map((b) => {
                  const reset = formatResetTime(b.reset_time);
                  return (
                    <div
                      key={b.id || b.label}
                      title={`${b.label}${reset ? ` · ${reset}` : ''}`}
                      className="grid grid-cols-[68px_1fr_34px] items-center gap-2 text-[0.72rem]"
                    >
                      <span className="truncate text-slate-600">{b.label}</span>
                      <div className="h-1.5 overflow-hidden rounded-full bg-slate-200">
                        <div
                          className={`h-full rounded-full ${quotaFillClass(b.remaining_percent)}`}
                          style={{ width: `${b.remaining_percent}%` }}
                        />
                      </div>
                      <strong className="tabular text-right text-slate-800">
                        {b.remaining_percent}%
                      </strong>
                    </div>
                  );
                })}
              </div>
            ) : (
              <span>Consultando cota…</span>
            )}
          </div>
        </div>

        <button
          type="button"
          onClick={onOpenSettings}
          aria-haspopup="dialog"
          className="flex w-full items-center justify-between gap-2 rounded-xl border border-[#c5d1e0] bg-white px-3 py-2 text-[0.82rem] font-bold text-slate-800 transition hover:border-[#1e3a5f] hover:bg-[#f8fafc]"
        >
          <span className="inline-flex items-center gap-2">
            <Settings className="h-4 w-4 text-[#1e3a5f]" aria-hidden="true" />
            <span>Configurações</span>
          </span>
          {prefs && (
            <span className="truncate rounded-md bg-[#edf3fa] px-2 py-0.5 text-[0.71rem] font-bold text-[#1e3a5f]">
              {prefs.ai_provider_short} · {cap(prefs.score_effort)} / {cap(prefs.tailor_effort)}
            </span>
          )}
        </button>

        {prefs && (
          <div className="flex flex-col gap-0.5 px-1 text-[0.7rem] text-slate-500" translate="no">
            <div className="truncate" title={prefs.profile_dir}>
              Perfil base:{' '}
              <code className="font-mono text-slate-700">{prefs.profile_dir || 'Não configurada'}</code>
            </div>
            <div className="truncate" title={prefs.pdf_output_dir || 'Não configurada'}>
              Pasta de PDFs:{' '}
              <code
                className={`font-mono ${
                  prefs.pdf_output_dir ? 'text-slate-700' : 'text-amber-700'
                }`}
              >
                {prefs.pdf_output_dir || 'Não configurada'}
              </code>
            </div>
          </div>
        )}
      </div>
    </aside>
  );
}
