import type {
  ApplicationStatus,
  PreferencesData,
  RunDetail,
  RunSummary,
  StatusPayload,
  TabId,
  UsageData,
} from './types';

async function parseJson<T>(res: Response, fallbackError: string): Promise<T> {
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const msg =
      (typeof data?.error === 'string' && data.error) ||
      (typeof data?.detail === 'string' && data.detail) ||
      fallbackError;
    throw new Error(msg);
  }
  return data as T;
}

export async function fetchRuns(): Promise<StatusPayload> {
  const res = await fetch('/api/runs', { cache: 'no-store' });
  return parseJson<StatusPayload>(res, 'Não foi possível carregar o histórico de vagas.');
}

export async function fetchRunDetail(runId: string): Promise<{ now: number; run: RunDetail }> {
  const res = await fetch(`/api/runs/${encodeURIComponent(runId)}`, { cache: 'no-store' });
  return parseJson<{ now: number; run: RunDetail }>(res, 'Análise não encontrada.');
}

export async function fetchPreferences(): Promise<PreferencesData> {
  const res = await fetch('/api/preferences', { cache: 'no-store' });
  return parseJson<PreferencesData>(res, 'Não foi possível carregar as configurações.');
}

export async function savePreferences(formData: FormData): Promise<PreferencesData> {
  const res = await fetch('/api/preferences', { method: 'POST', body: formData });
  return parseJson<PreferencesData>(res, 'Não foi possível salvar as configurações.');
}

export async function fetchUsage(forceRefresh = false): Promise<UsageData> {
  const res = await fetch(`/api/usage${forceRefresh ? '?refresh=1' : ''}`, { cache: 'no-store' });
  return parseJson<UsageData>(res, 'Cota indisponível no momento.');
}

export async function analyzeJob(payload: {
  empresa: string;
  vaga_texto: string;
  submission_id: string;
}): Promise<{ run: RunSummary; next_submission_id: string; duplicate?: boolean }> {
  const fd = new FormData();
  fd.append('empresa', payload.empresa);
  fd.append('vaga_texto', payload.vaga_texto);
  fd.append('submission_id', payload.submission_id);
  const res = await fetch('/api/analyze', { method: 'POST', body: fd });
  return parseJson(res, 'Não foi possível enviar a vaga.');
}

export async function generateResume(runId: string): Promise<{ run: RunDetail }> {
  const res = await fetch(`/api/runs/${encodeURIComponent(runId)}/generate`, { method: 'POST' });
  return parseJson<{ run: RunDetail }>(res, 'Não foi possível iniciar a geração do currículo.');
}

export async function retryAnalysis(runId: string): Promise<{ run: RunDetail }> {
  const res = await fetch(`/api/runs/${encodeURIComponent(runId)}/retry`, { method: 'POST' });
  return parseJson<{ run: RunDetail }>(res, 'Não foi possível reanalisar a vaga.');
}

export async function updateJobText(
  runId: string,
  vagaTexto: string,
  acao: 'regenerate' | 'reanalyze'
): Promise<{ run: RunDetail; next_tab: TabId }> {
  const fd = new FormData();
  fd.append('vaga_texto', vagaTexto);
  fd.append('acao', acao);
  const res = await fetch(`/api/runs/${encodeURIComponent(runId)}/update-job`, {
    method: 'POST',
    body: fd,
  });
  return parseJson<{ run: RunDetail; next_tab: TabId }>(res, 'Não foi possível salvar a descrição.');
}

export async function deleteRun(runId: string): Promise<{ deleted: boolean; run_id: string }> {
  const res = await fetch(`/api/runs/${encodeURIComponent(runId)}`, { method: 'DELETE' });
  return parseJson<{ deleted: boolean; run_id: string }>(res, 'Não foi possível excluir esta vaga.');
}

export async function updateApplication(
  runId: string,
  payload: {
    application_status?: ApplicationStatus;
    application_url?: string;
    application_notes?: string;
  }
): Promise<{ run: RunDetail }> {
  const res = await fetch(`/api/runs/${encodeURIComponent(runId)}/application`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  return parseJson<{ run: RunDetail }>(
    res,
    'Não foi possível atualizar o status da candidatura.'
  );
}

export function buildApplicationsExportUrl(opts: {
  status?: string;
  q?: string;
  minScore?: number;
  format?: 'xlsx' | 'csv';
}): string {
  const params = new URLSearchParams();
  if (opts.status && opts.status !== 'all') params.set('status', opts.status);
  if (opts.q && opts.q.trim()) params.set('q', opts.q.trim());
  if (opts.minScore !== undefined) params.set('min_score', String(opts.minScore));
  params.set('format', opts.format || 'xlsx');
  return `/api/applications/export?${params.toString()}`;
}

export async function pickFolder(
  initialDir: string,
  title: string
): Promise<{ path: string; cancelled: boolean }> {
  const fd = new FormData();
  fd.append('initial_dir', initialDir);
  fd.append('title', title);
  const res = await fetch('/api/pick-folder', { method: 'POST', body: fd });
  return parseJson<{ path: string; cancelled: boolean }>(
    res,
    'Não foi possível abrir o seletor de pastas.'
  );
}

export async function downloadCoverLetterPdf(
  runId: string,
  coverLetterText: string
): Promise<{ exportedPath: string | null; filename: string }> {
  const fd = new FormData();
  fd.append('cover_letter', coverLetterText);
  const res = await fetch(`/runs/${encodeURIComponent(runId)}/cover-letter/pdf`, {
    method: 'POST',
    body: fd,
  });
  if (!res.ok) {
    let msg = 'Não foi possível gerar o PDF da cover letter.';
    try {
      const data = await res.json();
      if (data?.detail) msg = data.detail;
    } catch {
      // ignora erro de parse
    }
    throw new Error(msg);
  }

  const blob = await res.blob();
  const disp = res.headers.get('content-disposition') || '';
  const match = disp.match(/filename="?([^";]+)"?/i);
  const filename = match ? match[1] : 'Cover-Letter.pdf';
  const exportedPath = res.headers.get('x-exported-path');

  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 4000);

  return { exportedPath, filename };
}
