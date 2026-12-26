import { memo, useDeferredValue, useMemo, useState } from 'react';
import {
  Briefcase,
  ChevronDown,
  ChevronUp,
  Loader2,
  PlusCircle,
  RefreshCw,
  Search,
  Settings,
} from 'lucide-react';
import {
  APPLICATION_STATUS_META,
  type PreferencesData,
  type RunSummary,
  type UsageData,
} from '../types';
import { formatResetTime, quotaFillClass, verdictMeta } from './ui';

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

function RunBadge({ run, isSelected }: { run: RunSummary; isSelected: boolean }) {
  if (run.status === 'queued') {
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-line bg-surface-tint px-2 py-0.5 text-[11px] font-bold text-muted">
        <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" />
        Fila
      </span>
    );
  }
  if (run.status === 'analyzing') {
    return (
      <span className="font-measure inline-flex items-center gap-1 rounded-full border border-indigo-border bg-indigo-soft px-2 py-0.5 text-[11px] font-bold text-indigo-ink">
        <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" />
        {run.progress_percent}%
      </span>
    );
  }
  if (run.status === 'generating') {
    return (
      <span className="font-measure inline-flex items-center gap-1 rounded-full border border-indigo-border bg-indigo-soft px-2 py-0.5 text-[11px] font-bold text-indigo-ink">
        <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" />
        PDF {run.progress_percent}%
      </span>
    );
  }
  if (run.status === 'error') {
    return (
      <span className="inline-flex items-center rounded-full border border-danger-border bg-danger-soft px-2 py-0.5 text-[11px] font-bold text-danger">
        Erro
      </span>
    );
  }
  if (run.nota_geral !== null) {
    if (isSelected) {
      return (
        <span className="font-measure inline-flex items-center rounded-full border border-brand-action bg-brand-action px-2 py-0.5 text-[11px] font-bold text-white">
          {run.nota_geral}
        </span>
      );
    }
    const { scorePillClass } = verdictMeta(run.veredito);
    return (
      <span
        className={`font-measure inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-bold ${scorePillClass}`}
      >
        {run.nota_geral}
      </span>
    );
  }
  return null;
}

const SidebarRunRow = memo(function SidebarRunRow({
  item,
  isSelected,
  onSelectRun,
}: {
  item: RunSummary;
  isSelected: boolean;
  onSelectRun: (runId: string) => void;
}) {
  const locked = item.is_initial_loading;
  return (
    <a
      href={locked ? '#' : `/runs/${item.run_id}`}
      aria-disabled={locked ? 'true' : undefined}
      tabIndex={locked ? -1 : undefined}
      title={locked ? 'Aguardando conclusão da análise…' : item.cargo}
      onClick={(e) => {
        e.preventDefault();
        if (!locked) onSelectRun(item.run_id);
      }}
      className={`group flex flex-col gap-1 rounded-lg border px-3 py-2.5 transition duration-150 ${
        locked
          ? 'cursor-not-allowed border-line bg-surface-tint opacity-80'
          : isSelected
            ? 'border-ink bg-surface shadow-[0_1px_3px_rgba(42,43,46,0.08)]'
            : 'border-transparent bg-transparent hover:border-line hover:bg-surface/80'
      }`}
    >
      <div className="flex items-start justify-between gap-2">
        <span className="truncate text-[0.84rem] font-bold text-ink">{item.cargo}</span>
        <span className="shrink-0">
          <RunBadge run={item} isSelected={isSelected} />
        </span>
      </div>
      <div className="flex items-center justify-between gap-2 text-[0.74rem] text-muted">
        <span className="truncate font-medium">{item.empresa}</span>
        <span className="inline-flex shrink-0 items-center gap-1 font-semibold uppercase tracking-wide text-muted">
          {item.application_status !== 'salva' ? (
            <span
              className={`rounded-full border px-1.5 py-0.5 text-[10px] font-bold normal-case tracking-normal ${
                APPLICATION_STATUS_META[item.application_status].badgeClass
              }`}
            >
              {APPLICATION_STATUS_META[item.application_status].shortLabel}
            </span>
          ) : null}
          {item.has_resume ? (
            <span className="rounded bg-indigo-soft px-1.5 py-0.5 text-[10px] font-bold text-indigo-ink">
              PDF
            </span>
          ) : null}
          {item.idioma_vaga}
        </span>
      </div>
      {locked ? (
        <div className="mt-1 h-1.5 w-full overflow-hidden rounded-full bg-track">
          <div
            className="h-full rounded-full bg-brand transition-all duration-300"
            style={{ width: `${Math.max(5, item.progress_percent)}%` }}
          />
        </div>
      ) : null}
    </a>
  );
});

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
  const deferredSearch = useDeferredValue(search);
  const [onlyStrong, setOnlyStrong] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const activeApplicationsCount = useMemo(
    () => runs.filter((r) => r.application_status !== 'salva').length,
    [runs]
  );

  const filteredRuns = useMemo(() => {
    const q = deferredSearch.trim().toLowerCase();
    return runs.filter((item) => {
      const hay = `${item.cargo} ${item.empresa}`.toLowerCase();
      const matchesQuery = !q || hay.includes(q);
      const matchesStrong = !onlyStrong || (item.nota_geral !== null && item.nota_geral >= 75);
      return matchesQuery && matchesStrong;
    });
  }, [runs, deferredSearch, onlyStrong]);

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
      className="flex flex-col gap-3 border-b border-line bg-rail px-4 py-3 lg:sticky lg:top-0 lg:h-screen lg:gap-3.5 lg:border-b-0 lg:border-r lg:pb-4 lg:pt-5"
    >
      <div className="flex items-center justify-between gap-2 lg:border-b lg:border-line lg:pb-3">
        <a
          href="/"
          onClick={(e) => {
            e.preventDefault();
            setMobileMenuOpen(false);
            onNavigateHome();
          }}
          title="Voltar para Nova Análise"
          translate="no"
          className="inline-flex items-center gap-2.5 rounded-lg px-1 py-0.5 text-ink transition duration-150 hover:bg-surface/70"
        >
          <img
            src="/static/logo.png"
            alt=""
            width={32}
            height={32}
            className="h-8 w-8 rounded-lg border border-line bg-surface object-contain p-0.5"
          />
          <span className="flex flex-col leading-tight">
            <span className="text-[1.02rem] font-extrabold tracking-tight text-ink">
              Currículo Match
            </span>
            <span className="text-[0.72rem] font-medium text-muted">
              Score e currículo sob medida
            </span>
          </span>
        </a>

        <div className="flex items-center gap-1.5 lg:hidden">
          <button
            type="button"
            onClick={() => setMobileMenuOpen((v) => !v)}
            aria-expanded={mobileMenuOpen}
            className="inline-flex items-center gap-1.5 rounded-lg border border-line-strong bg-surface px-2.5 py-1.5 text-[0.78rem] font-bold text-ink"
          >
            <span>Vagas ({runs.length})</span>
            {mobileMenuOpen ? (
              <ChevronUp className="h-3.5 w-3.5" aria-hidden="true" />
            ) : (
              <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
            )}
          </button>
          <button
            type="button"
            onClick={onOpenSettings}
            aria-label="Abrir configurações"
            className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-line-strong bg-surface text-indigo-ink"
          >
            <Settings className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>
      </div>

      <div
        className={`${
          mobileMenuOpen ? 'flex' : 'hidden'
        } min-h-0 flex-1 flex-col gap-3.5 lg:flex`}
      >
      <nav aria-label="Navegação principal" className="grid grid-cols-2 gap-1.5">
        <a
          href="/"
          onClick={(e) => {
            e.preventDefault();
            setMobileMenuOpen(false);
            onNavigateHome();
          }}
          className={`inline-flex items-center justify-center gap-1.5 rounded-lg border px-2.5 py-2 text-[0.78rem] font-bold transition duration-150 ${
            currentView === 'home'
              ? 'border-ink bg-ink text-ground shadow-[0_1px_2px_rgba(42,43,46,0.14)]'
              : 'border-line bg-surface text-ink hover:border-line-strong hover:bg-ground'
          }`}
        >
          <PlusCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>Nova Análise</span>
        </a>
        <a
          href="/candidaturas"
          onClick={(e) => {
            e.preventDefault();
            setMobileMenuOpen(false);
            onNavigateApplications();
          }}
          className={`inline-flex items-center justify-center gap-1.5 rounded-lg border px-2.5 py-2 text-[0.78rem] font-bold transition duration-150 ${
            currentView === 'applications'
              ? 'border-ink bg-ink text-ground shadow-[0_1px_2px_rgba(42,43,46,0.14)]'
              : 'border-line bg-surface text-ink hover:border-line-strong hover:bg-ground'
          }`}
        >
          <Briefcase className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>Candidaturas</span>
          {activeApplicationsCount > 0 ? (
            <span
              className={`tabular rounded-full px-1.5 py-0.5 text-[10px] font-bold leading-none ${
                currentView === 'applications'
                  ? 'bg-brand-action text-white'
                  : 'bg-indigo-soft text-indigo-ink'
              }`}
            >
              {activeApplicationsCount}
            </span>
          ) : null}
        </a>
      </nav>

      <div className="flex items-center justify-between gap-2 text-[0.76rem] font-bold text-muted">
        <span>
          Vagas analisadas (<span className="font-measure text-ink">{runs.length}</span>)
        </span>
        {hasBusy ? (
          <span className="inline-flex items-center gap-1 rounded-full border border-indigo-border bg-indigo-soft px-2 py-0.5 text-[11px] font-bold text-indigo-ink">
            <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" />
            Em andamento
          </span>
        ) : null}
      </div>

      <div className="flex items-center gap-1.5">
        <div className="relative flex-1">
          <Search
            className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted-soft"
            aria-hidden="true"
          />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filtrar empresa ou cargo…"
            aria-label="Filtrar vagas por empresa ou cargo"
            autoComplete="off"
            className="w-full rounded-lg border border-line-strong bg-surface py-1.5 pl-8 pr-2.5 text-[0.8rem] text-ink placeholder:text-muted-soft transition duration-150 focus:border-brand focus:outline-none"
          />
        </div>
        <button
          type="button"
          onClick={() => setOnlyStrong((v) => !v)}
          aria-pressed={onlyStrong}
          title="Mostrar apenas vagas com score 75 ou maior"
          className={`tabular shrink-0 rounded-lg border px-2.5 py-1.5 text-[0.75rem] font-bold transition duration-150 ${
            onlyStrong
              ? 'border-ink bg-ink text-ground'
              : 'border-line-strong bg-surface text-muted hover:border-ink/40 hover:text-ink'
          }`}
        >
          ≥ 75
        </button>
      </div>

      <div className="flex flex-1 flex-col gap-1 overflow-y-auto pr-0.5">
        {runs.length === 0 ? (
          <div className="rounded-lg border border-dashed border-line-strong bg-ground/80 px-3.5 py-5 text-center text-[0.82rem] leading-relaxed text-muted">
            Cole sua primeira vaga ao lado para começar a acompanhar o histórico aqui.
          </div>
        ) : filteredRuns.length === 0 ? (
          <div className="rounded-lg border border-dashed border-line-strong bg-ground/80 px-3.5 py-5 text-center text-[0.82rem] leading-relaxed text-muted">
            Nenhuma vaga encontrada com esse filtro.
          </div>
        ) : (
          filteredRuns.map((item) => (
            <SidebarRunRow
              key={item.run_id}
              item={item}
              isSelected={selectedRunId === item.run_id}
              onSelectRun={(id) => {
                setMobileMenuOpen(false);
                onSelectRun(id);
              }}
            />
          ))
        )}
      </div>

      <div className="mt-auto flex flex-col gap-2 border-t border-line pt-3">
        <div className="rounded-lg border border-line bg-surface px-3 py-2.5">
          <div className="mb-1.5 flex items-center justify-between gap-2 text-[0.74rem] font-bold text-ink">
            <span className="truncate">{quotaTitle}</span>
            {prefs?.supports_usage ? (
              <button
                type="button"
                onClick={onRefreshUsage}
                disabled={usageLoading}
                aria-label="Atualizar cota disponível"
                title="Atualizar cota"
                className="inline-flex h-6 w-6 items-center justify-center rounded-md text-muted transition hover:bg-rail hover:text-ink disabled:opacity-50"
              >
                <RefreshCw
                  className={`h-3.5 w-3.5 ${usageLoading ? 'animate-spin' : ''}`}
                  aria-hidden="true"
                />
              </button>
            ) : null}
          </div>
          <div className="text-[0.74rem] text-muted">
            {!prefs ? (
              <span>Carregando…</span>
            ) : !prefs.supports_usage ? (
              <div className="truncate">
                <span translate="no" className="font-semibold text-ink">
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
                      <span className="truncate text-muted">{b.label}</span>
                      <div className="h-1.5 overflow-hidden rounded-full bg-track">
                        <div
                          className={`h-full rounded-full ${quotaFillClass(b.remaining_percent)}`}
                          style={{ width: `${b.remaining_percent}%` }}
                        />
                      </div>
                      <strong className="font-measure text-right text-ink">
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
          className="flex w-full items-center justify-between gap-1.5 rounded-lg border border-line-strong bg-surface px-2.5 py-2 text-[0.8rem] font-bold text-ink transition duration-150 hover:border-ink hover:bg-ground"
        >
          <span className="inline-flex shrink-0 items-center gap-1.5">
            <Settings className="h-4 w-4 text-indigo-ink" aria-hidden="true" />
            <span>Configurações</span>
          </span>
          {prefs ? (
            <span className="truncate rounded-md bg-indigo-soft px-1.5 py-0.5 text-[0.7rem] font-semibold text-indigo-ink">
              {prefs.ai_provider_short} · {cap(prefs.score_effort)} / {cap(prefs.tailor_effort)}
            </span>
          ) : null}
        </button>

        {prefs ? (
          <div className="flex flex-col gap-0.5 px-1 text-[0.7rem] text-muted" translate="no">
            <div className="truncate" title={prefs.profile_dir}>
              Perfil base:{' '}
              <code className="font-mono text-ink">{prefs.profile_dir || 'Não configurada'}</code>
            </div>
            <div className="truncate" title={prefs.pdf_output_dir || 'Não configurada'}>
              Pasta de PDFs:{' '}
              <code
                className={`font-mono ${
                  prefs.pdf_output_dir ? 'text-ink' : 'text-warn'
                }`}
              >
                {prefs.pdf_output_dir || 'Não configurada'}
              </code>
            </div>
          </div>
        ) : null}
      </div>
      </div>
    </aside>
  );
}
