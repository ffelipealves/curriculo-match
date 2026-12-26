import { useMemo, useState } from 'react';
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

interface ApplicationsViewProps {
  runs: RunSummary[];
  onSelectRun: (runId: string) => void;
  onNavigateHome: () => void;
  onApplicationUpdated: (runId: string, nextStatus: ApplicationStatus, appliedAt: string | null) => void;
  onToast: (message: string, isError?: boolean) => void;
}

type StatusFilter = 'active' | 'all' | ApplicationStatus;
type SortKey = 'recent' | 'score' | 'company';

export function ApplicationsView({
  runs,
  onSelectRun,
  onNavigateHome,
  onApplicationUpdated,
  onToast,
}: ApplicationsViewProps) {
  const [statusFilter, setStatusFilter] = useState<StatusFilter>('all');
  const [query, setQuery] = useState('');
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
    const q = query.trim().toLowerCase();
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
  }, [runs, statusFilter, query, onlyStrong, sortBy]);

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

  const funnelStages: ApplicationStatus[] = [
    'aplicada',
    'testes',
    'entrevista',
    'devolutiva_positiva',
    'devolutiva_negativa',
  ];

  return (
    <div className="flex flex-col gap-5">
      {/* Cabeçalho + Exportação */}
      <section className="rounded-2xl border border-[#dbe3ee] bg-white p-6 shadow-xs">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h2 className="text-[1.35rem] font-extrabold tracking-tight text-slate-900">
              Acompanhamento de Candidaturas
            </h2>
            <p className="mt-1 text-[0.9rem] text-slate-600">
              Acompanhe o funil das vagas analisadas, atualize etapas rapidamente e exporte sua
              planilha para Excel.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <a
              href={xlsxUrl}
              className="inline-flex items-center gap-2 rounded-xl bg-[#1e3a5f] px-4 py-2.5 text-[0.86rem] font-bold text-white transition hover:bg-[#152b47]"
            >
              <FileSpreadsheet className="h-4 w-4" aria-hidden="true" />
              Exportar Excel (.xlsx)
            </a>
            <a
              href={csvUrl}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[#c5d1e0] bg-white px-3.5 py-2.5 text-[0.84rem] font-bold text-slate-700 transition hover:bg-slate-50"
            >
              <Download className="h-4 w-4" aria-hidden="true" />
              CSV
            </a>
          </div>
        </div>

        {/* Cards KPI do Funil (clicáveis para filtrar) */}
        <div className="mt-5 grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-6">
          <button
            type="button"
            onClick={() => setStatusFilter(statusFilter === 'active' ? 'all' : 'active')}
            aria-pressed={statusFilter === 'active'}
            className={`flex flex-col items-start rounded-xl border p-3 text-left transition ${
              statusFilter === 'active'
                ? 'border-[#1e3a5f] bg-[#edf3fa] shadow-[0_0_0_2px_rgba(30,58,95,0.12)]'
                : 'border-[#dbe3ee] bg-[#f8fafc] hover:border-slate-300'
            }`}
          >
            <span className="text-[0.72rem] font-bold text-slate-500">Em funil</span>
            <span className="tabular mt-1 text-[1.4rem] font-extrabold leading-none text-[#1e3a5f]">
              {counts.activeTotal}
            </span>
          </button>

          {funnelStages.map((stage) => {
            const meta = APPLICATION_STATUS_META[stage];
            const active = statusFilter === stage;
            return (
              <button
                key={stage}
                type="button"
                onClick={() => setStatusFilter(active ? 'all' : stage)}
                aria-pressed={active}
                className={`flex flex-col items-start rounded-xl border p-3 text-left transition ${
                  active
                    ? 'border-[#1e3a5f] bg-[#edf3fa] shadow-[0_0_0_2px_rgba(30,58,95,0.12)]'
                    : 'border-[#dbe3ee] bg-[#f8fafc] hover:border-slate-300'
                }`}
              >
                <span className="truncate text-[0.72rem] font-bold text-slate-500">
                  {meta.label}
                </span>
                <span className="tabular mt-1 text-[1.4rem] font-extrabold leading-none text-slate-900">
                  {counts[stage]}
                </span>
              </button>
            );
          })}
        </div>
      </section>

      {/* Filtros + Tabela */}
      <section className="rounded-2xl border border-[#dbe3ee] bg-white p-5 shadow-xs sm:p-6">
        <div className="mb-4 flex flex-wrap items-center gap-2.5">
          <div className="relative min-w-[200px] flex-1">
            <Search
              className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
              aria-hidden="true"
            />
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Buscar por empresa, cargo ou anotação…"
              aria-label="Buscar candidaturas"
              className="w-full rounded-xl border border-[#c5d1e0] bg-[#f8fafc] py-2 pl-9 pr-3 text-[0.86rem] text-slate-900 placeholder:text-slate-400 focus:border-[#0284c7] focus:bg-white focus:outline-none"
            />
          </div>

          <select
            aria-label="Filtrar por etapa"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value as StatusFilter)}
            className="rounded-xl border border-[#c5d1e0] bg-[#f8fafc] px-3 py-2 text-[0.84rem] font-semibold text-slate-800 focus:border-[#0284c7] focus:bg-white focus:outline-none"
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
            className={`tabular rounded-xl border px-3 py-2 text-[0.82rem] font-bold transition ${
              onlyStrong
                ? 'border-[#1e3a5f] bg-[#1e3a5f] text-white'
                : 'border-[#c5d1e0] bg-[#f8fafc] text-slate-700 hover:bg-slate-100'
            }`}
          >
            Score ≥ 75
          </button>

          <select
            aria-label="Ordenar por"
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value as SortKey)}
            className="rounded-xl border border-[#c5d1e0] bg-[#f8fafc] px-3 py-2 text-[0.84rem] font-semibold text-slate-800 focus:border-[#0284c7] focus:bg-white focus:outline-none"
          >
            <option value="recent">Mais recentes</option>
            <option value="score">Maior score</option>
            <option value="company">Empresa (A–Z)</option>
          </select>
        </div>

        {filteredRuns.length === 0 ? (
          <div className="flex flex-col items-center gap-3 rounded-xl border border-dashed border-[#c5d1e0] bg-[#f8fafc] px-6 py-12 text-center">
            <p className="text-[0.92rem] font-semibold text-slate-700">
              {runs.length === 0
                ? 'Nenhuma vaga analisada ainda.'
                : 'Nenhuma candidatura encontrada com esses filtros.'}
            </p>
            {runs.length === 0 ? (
              <button
                type="button"
                onClick={onNavigateHome}
                className="inline-flex items-center gap-2 rounded-xl bg-[#1e3a5f] px-4 py-2 text-[0.86rem] font-bold text-white transition hover:bg-[#152b47]"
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
                className="rounded-xl border border-[#c5d1e0] bg-white px-3.5 py-2 text-[0.82rem] font-bold text-slate-700 hover:bg-slate-50"
              >
                Limpar filtros
              </button>
            )}
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-[0.85rem]">
              <thead>
                <tr className="border-b border-[#dbe3ee] text-[0.74rem] font-bold text-slate-500">
                  <th className="py-2.5 pr-4">Vaga / Empresa</th>
                  <th className="px-3 py-2.5 text-center">Score</th>
                  <th className="px-3 py-2.5">Status</th>
                  <th className="px-3 py-2.5">Aplicada em</th>
                  <th className="px-3 py-2.5 text-center">Currículo</th>
                  <th className="py-2.5 pl-3">Anotações</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredRuns.map((run) => {
                  const scoreTone =
                    run.veredito === 'forte'
                      ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
                      : run.veredito === 'medio'
                        ? 'border-amber-200 bg-amber-50 text-amber-700'
                        : 'border-red-200 bg-red-50 text-red-700';

                  return (
                    <tr key={run.run_id} className="transition hover:bg-[#f8fafc]">
                      <td className="max-w-[260px] py-3 pr-4">
                        <div className="flex items-start gap-1.5">
                          <div className="min-w-0">
                            <button
                              type="button"
                              disabled={run.is_initial_loading}
                              onClick={() => onSelectRun(run.run_id)}
                              className="block max-w-full truncate text-left font-bold text-slate-900 hover:text-[#1e3a5f] hover:underline disabled:cursor-not-allowed disabled:opacity-60"
                            >
                              {run.cargo}
                            </button>
                            <div className="mt-0.5 flex items-center gap-1.5 text-[0.76rem] text-slate-500">
                              <span className="truncate font-medium">{run.empresa}</span>
                              {run.idioma_vaga && (
                                <span className="uppercase text-slate-400">
                                  · {run.idioma_vaga}
                                </span>
                              )}
                            </div>
                          </div>
                          {run.application_url.startsWith('http') && (
                            <a
                              href={run.application_url}
                              target="_blank"
                              rel="noopener noreferrer"
                              title="Abrir link da vaga"
                              className="mt-0.5 shrink-0 text-slate-400 hover:text-[#0284c7]"
                            >
                              <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                            </a>
                          )}
                        </div>
                      </td>

                      <td className="px-3 py-3 text-center">
                        {run.nota_geral !== null ? (
                          <span
                            className={`tabular inline-flex rounded-full border px-2.5 py-0.5 text-[0.76rem] font-bold ${scoreTone}`}
                          >
                            {run.nota_geral}
                          </span>
                        ) : (
                          <span className="text-slate-400">—</span>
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
                              className="bg-white font-semibold text-slate-800"
                            >
                              {APPLICATION_STATUS_META[st].label}
                            </option>
                          ))}
                        </select>
                      </td>

                      <td className="tabular whitespace-nowrap px-3 py-3 text-[0.78rem] text-slate-600">
                        {run.applied_at || <span className="text-slate-400">—</span>}
                      </td>

                      <td className="px-3 py-3 text-center">
                        {run.has_resume ? (
                          <a
                            href={`/runs/${run.run_id}/pdf`}
                            title="Baixar currículo PDF"
                            className="inline-flex items-center gap-1 rounded-lg border border-[#dbe3ee] bg-[#edf3fa] px-2 py-1 text-[0.72rem] font-bold text-[#1e3a5f] hover:bg-blue-100"
                          >
                            <FileText className="h-3 w-3" aria-hidden="true" />
                            PDF
                          </a>
                        ) : (
                          <span className="text-slate-400">—</span>
                        )}
                      </td>

                      <td className="max-w-[240px] py-3 pl-3 text-[0.78rem] text-slate-600">
                        {run.application_notes ? (
                          <span className="line-clamp-2" title={run.application_notes}>
                            {run.application_notes}
                          </span>
                        ) : (
                          <button
                            type="button"
                            onClick={() => onSelectRun(run.run_id)}
                            className="text-[0.74rem] text-slate-400 hover:text-[#1e3a5f] hover:underline"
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
