import { useDeferredValue, useMemo, useState } from 'react';
import {
  Download,
  ExternalLink,
  FileSpreadsheet,
  FileText,
  PlusCircle,
  Search,
} from 'lucide-react';
import { buildApplicationsExportUrl, updateApplication } from '../api';
import {
  APPLICATION_STATUS_META,
  APPLICATION_STATUS_ORDER,
  type ApplicationStatus,
  type RunSummary,
} from '../types';
import {
  BTN_PRIMARY_CLASS,
  BTN_SECONDARY_CLASS,
  INPUT_CLASS,
  PANEL_CLASS,
  verdictMeta,
} from './ui';

interface ApplicationsViewProps {
  runs: RunSummary[];
  onSelectRun: (runId: string) => void;
  onNavigateHome: () => void;
  onApplicationUpdated: (runId: string, nextStatus: ApplicationStatus, appliedAt: string | null) => void;
  onToast: (message: string, isError?: boolean) => void;
}

type StatusFilter = 'active' | 'all' | ApplicationStatus;
type SortKey = 'recent' | 'score' | 'company';

const FUNNEL_STAGES: ApplicationStatus[] = [
  'aplicada',
  'testes',
  'entrevista',
  'devolutiva_positiva',
  'devolutiva_negativa',
];

export function ApplicationsView({
  runs,
  onSelectRun,
  onNavigateHome,
  onApplicationUpdated,
  onToast,
}: ApplicationsViewProps) {
  const [statusFilter, setStatusFilter] = useState<StatusFilter>('all');
  const [query, setQuery] = useState('');
  const deferredQuery = useDeferredValue(query);
  const [onlyStrong, setOnlyStrong] = useState(false);
  const [sortBy, setSortBy] = useState<SortKey>('recent');
  const [updatingId, setUpdatingId] = useState<string | null>(null);

  const counts = useMemo(() => {
    const map: Record<ApplicationStatus, number> = {
      salva: 0,
      aplicada: 0,
      testes: 0,
      entrevista: 0,
      devolutiva_positiva: 0,
      devolutiva_negativa: 0,
    };
    for (const r of runs) {
      map[r.application_status] = (map[r.application_status] || 0) + 1;
    }
    const activeTotal =
      map.aplicada +
      map.testes +
      map.entrevista +
      map.devolutiva_positiva +
      map.devolutiva_negativa;
    return { ...map, activeTotal, total: runs.length };
  }, [runs]);

  const filteredRuns = useMemo(() => {
    const q = deferredQuery.trim().toLowerCase();
    const list = runs.filter((r) => {
      if (statusFilter === 'active' && r.application_status === 'salva') return false;
      if (
        statusFilter !== 'all' &&
        statusFilter !== 'active' &&
        r.application_status !== statusFilter
      ) {
        return false;
      }
      if (onlyStrong && (r.nota_geral === null || r.nota_geral < 75)) return false;
      if (q) {
        const hay = `${r.empresa} ${r.cargo} ${r.application_notes}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    if (sortBy === 'score') {
      return [...list].sort((a, b) => (b.nota_geral ?? -1) - (a.nota_geral ?? -1));
    }
    if (sortBy === 'company') {
      return [...list].sort((a, b) => a.empresa.localeCompare(b.empresa, 'pt-BR'));
    }
    return list;
  }, [runs, statusFilter, deferredQuery, onlyStrong, sortBy]);

  async function handleInlineStatusChange(run: RunSummary, nextStatus: ApplicationStatus) {
    if (updatingId === run.run_id || nextStatus === run.application_status) return;
    setUpdatingId(run.run_id);
    try {
      const res = await updateApplication(run.run_id, { application_status: nextStatus });
      onApplicationUpdated(run.run_id, res.run.application_status, res.run.applied_at);
      onToast(`${run.empresa}: ${APPLICATION_STATUS_META[nextStatus].label}`);
    } catch (err) {
      onToast(err instanceof Error ? err.message : 'Erro ao atualizar status.', true);
    } finally {
      setUpdatingId(null);
    }
  }

  const xlsxUrl = buildApplicationsExportUrl({
    status: statusFilter,
    q: query,
    minScore: onlyStrong ? 75 : undefined,
    format: 'xlsx',
  });
  const csvUrl = buildApplicationsExportUrl({
    status: statusFilter,
    q: query,
    minScore: onlyStrong ? 75 : undefined,
    format: 'csv',
  });

  return (
    <div className="flex flex-col gap-5">
      <section className={`${PANEL_CLASS} p-6`}>
        <div className="flex flex-col gap-4 md:flex-row md:items-start md:justify-between">
          <div className="min-w-0 flex-1">
            <h1 className="text-balance text-[1.45rem] font-extrabold tracking-tight text-ink">
              Acompanhamento de Candidaturas
            </h1>
            <p className="mt-1 max-w-xl text-[0.9rem] text-muted">
              Acompanhe o funil das vagas analisadas, atualize etapas rapidamente e exporte sua
              planilha para Excel.
            </p>
          </div>

          <div className="flex shrink-0 flex-wrap items-center gap-2">
            <a href={xlsxUrl} className={`${BTN_PRIMARY_CLASS} py-2.5`}>
              <FileSpreadsheet className="h-4 w-4" aria-hidden="true" />
              Exportar Excel (.xlsx)
            </a>
            <a href={csvUrl} className={`${BTN_SECONDARY_CLASS} py-2.5`}>
              <Download className="h-4 w-4" aria-hidden="true" />
              CSV
            </a>
          </div>
        </div>

        <div className="mt-5 grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-6">
          <button
            type="button"
            onClick={() => setStatusFilter(statusFilter === 'active' ? 'all' : 'active')}
            aria-pressed={statusFilter === 'active'}
            className={`flex flex-col items-start rounded-lg border p-3 text-left transition duration-150 ${
              statusFilter === 'active'
                ? 'border-ink bg-ink text-ground shadow-[0_1px_3px_rgba(42,43,46,0.14)]'
                : 'border-line bg-ground text-ink hover:border-line-strong hover:bg-rail'
            }`}
          >
            <span
              className={`text-[0.72rem] font-bold ${
                statusFilter === 'active' ? 'text-ground/80' : 'text-muted'
              }`}
            >
              Em funil
            </span>
            <span
              className={`font-measure mt-1 text-[1.45rem] font-bold leading-none ${
                statusFilter === 'active' ? 'text-brand' : 'text-indigo-ink'
              }`}
            >
              {counts.activeTotal}
            </span>
          </button>

          {FUNNEL_STAGES.map((stage) => {
            const meta = APPLICATION_STATUS_META[stage];
            const active = statusFilter === stage;
            return (
              <button
                key={stage}
                type="button"
                onClick={() => setStatusFilter(active ? 'all' : stage)}
                aria-pressed={active}
                className={`flex flex-col items-start rounded-lg border p-3 text-left transition duration-150 ${
                  active
                    ? 'border-ink bg-ink text-ground shadow-[0_1px_3px_rgba(42,43,46,0.14)]'
                    : 'border-line bg-ground text-ink hover:border-line-strong hover:bg-rail'
                }`}
              >
                <span
                  className={`truncate text-[0.72rem] font-bold ${
                    active ? 'text-ground/80' : 'text-muted'
                  }`}
                >
                  {meta.label}
                </span>
                <span
                  className={`font-measure mt-1 text-[1.45rem] font-bold leading-none ${
                    active ? 'text-ground' : 'text-ink'
                  }`}
                >
                  {counts[stage]}
                </span>
              </button>
            );
          })}
        </div>
      </section>

      <section className={`${PANEL_CLASS} p-5 sm:p-6`}>
        <div className="mb-4 flex flex-wrap items-center gap-2.5">
          <div className="relative min-w-[200px] flex-1">
            <Search
              className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-soft"
              aria-hidden="true"
            />
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Buscar por empresa, cargo ou anotação…"
              aria-label="Buscar candidaturas"
              className={`${INPUT_CLASS} w-full py-2 pl-9 pr-3`}
            />
          </div>

          <select
            aria-label="Filtrar por etapa"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value as StatusFilter)}
            className={`${INPUT_CLASS} font-semibold`}
          >
            <option value="all">Todas as vagas ({counts.total})</option>
            <option value="active">Apenas aplicadas / em funil ({counts.activeTotal})</option>
            {APPLICATION_STATUS_ORDER.map((st) => (
              <option key={st} value={st}>
                {APPLICATION_STATUS_META[st].label} ({counts[st]})
              </option>
            ))}
          </select>

          <button
            type="button"
            onClick={() => setOnlyStrong((v) => !v)}
            aria-pressed={onlyStrong}
            className={`tabular rounded-lg border px-3 py-2 text-[0.82rem] font-bold transition duration-150 ${
              onlyStrong
                ? 'border-ink bg-ink text-ground'
                : 'border-line-strong bg-ground text-ink hover:border-ink/40 hover:bg-rail'
            }`}
          >
            Score ≥ 75
          </button>

          <select
            aria-label="Ordenar por"
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value as SortKey)}
            className={`${INPUT_CLASS} font-semibold`}
          >
            <option value="recent">Mais recentes</option>
            <option value="score">Maior score</option>
            <option value="company">Empresa (A–Z)</option>
          </select>
        </div>

        {filteredRuns.length === 0 ? (
          <div className="flex flex-col items-center gap-3 rounded-lg border border-dashed border-line-strong bg-ground px-6 py-12 text-center">
            <p className="text-[0.92rem] font-semibold text-ink">
              {runs.length === 0
                ? 'Nenhuma vaga analisada ainda.'
                : 'Nenhuma candidatura encontrada com esses filtros.'}
            </p>
            {runs.length === 0 ? (
              <button
                type="button"
                onClick={onNavigateHome}
                className={BTN_PRIMARY_CLASS}
              >
                <PlusCircle className="h-4 w-4" aria-hidden="true" />
                Analisar primeira vaga
              </button>
            ) : (
              <button
                type="button"
                onClick={() => {
                  setStatusFilter('all');
                  setQuery('');
                  setOnlyStrong(false);
                }}
                className={BTN_SECONDARY_CLASS}
              >
                Limpar filtros
              </button>
            )}
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-[0.85rem]">
              <thead>
                <tr className="border-b border-line text-[0.74rem] font-bold text-muted">
                  <th className="py-2.5 pr-4">Vaga / Empresa</th>
                  <th className="px-3 py-2.5 text-center">Score</th>
                  <th className="px-3 py-2.5">Status</th>
                  <th className="px-3 py-2.5">Aplicada em</th>
                  <th className="px-3 py-2.5 text-center">Currículo</th>
                  <th className="py-2.5 pl-3">Anotações</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line/70">
                {filteredRuns.map((run) => {
                  const { scorePillClass } = verdictMeta(run.veredito);

                  return (
                    <tr key={run.run_id} className="transition duration-150 hover:bg-ground">
                      <td className="max-w-[260px] py-3 pr-4">
                        <div className="flex items-start gap-1.5">
                          <div className="min-w-0">
                            <button
                              type="button"
                              disabled={run.is_initial_loading}
                              onClick={() => onSelectRun(run.run_id)}
                              className="block max-w-full truncate text-left font-bold text-ink hover:text-brand-ink hover:underline disabled:cursor-not-allowed disabled:opacity-60"
                            >
                              {run.cargo}
                            </button>
                            <div className="mt-0.5 flex items-center gap-1.5 text-[0.76rem] text-muted">
                              <span className="truncate font-medium">{run.empresa}</span>
                              {run.idioma_vaga ? (
                                <span className="uppercase text-muted-soft">
                                  · {run.idioma_vaga}
                                </span>
                              ) : null}
                            </div>
                          </div>
                          {run.application_url.startsWith('http') ? (
                            <a
                              href={run.application_url}
                              target="_blank"
                              rel="noopener noreferrer"
                              title="Abrir link da vaga"
                              className="mt-0.5 shrink-0 text-muted-soft hover:text-brand-ink"
                            >
                              <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                            </a>
                          ) : null}
                        </div>
                      </td>

                      <td className="px-3 py-3 text-center">
                        {run.nota_geral !== null ? (
                          <span
                            className={`font-measure inline-flex rounded-full border px-2.5 py-0.5 text-[0.76rem] font-bold ${scorePillClass}`}
                          >
                            {run.nota_geral}
                          </span>
                        ) : (
                          <span className="text-muted-soft">—</span>
                        )}
                      </td>

                      <td className="px-3 py-3">
                        <select
                          aria-label={`Status de ${run.empresa}`}
                          value={run.application_status}
                          disabled={updatingId === run.run_id}
                          onChange={(e) =>
                            void handleInlineStatusChange(
                              run,
                              e.target.value as ApplicationStatus
                            )
                          }
                          className={`rounded-full border px-2.5 py-1 text-[0.76rem] font-bold transition focus:outline-none ${
                            APPLICATION_STATUS_META[run.application_status].badgeClass
                          }`}
                        >
                          {APPLICATION_STATUS_ORDER.map((st) => (
                            <option
                              key={st}
                              value={st}
                              className="bg-surface font-semibold text-ink"
                            >
                              {APPLICATION_STATUS_META[st].label}
                            </option>
                          ))}
                        </select>
                      </td>

                      <td className="tabular whitespace-nowrap px-3 py-3 text-[0.78rem] text-muted">
                        {run.applied_at || <span className="text-muted-soft">—</span>}
                      </td>

                      <td className="px-3 py-3 text-center">
                        {run.has_resume ? (
                          <a
                            href={`/runs/${run.run_id}/pdf`}
                            title="Baixar currículo PDF"
                            className="inline-flex items-center gap-1 rounded-md border border-indigo-border bg-indigo-soft px-2 py-1 text-[0.72rem] font-bold text-indigo-ink transition hover:bg-indigo hover:text-white"
                          >
                            <FileText className="h-3 w-3" aria-hidden="true" />
                            PDF
                          </a>
                        ) : (
                          <span className="text-muted-soft">—</span>
                        )}
                      </td>

                      <td className="max-w-[240px] py-3 pl-3 text-[0.78rem] text-muted">
                        {run.application_notes ? (
                          <span className="line-clamp-2" title={run.application_notes}>
                            {run.application_notes}
                          </span>
                        ) : (
                          <button
                            type="button"
                            onClick={() => onSelectRun(run.run_id)}
                            className="text-[0.74rem] text-muted-soft hover:text-brand-ink hover:underline"
                          >
                            Adicionar nota…
                          </button>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
