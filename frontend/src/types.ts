export type RunStatus = 'queued' | 'analyzing' | 'generating' | 'ready' | 'error';
export type ApplicationStatus =
  | 'salva'
  | 'aplicada'
  | 'testes'
  | 'entrevista'
  | 'devolutiva_positiva'
  | 'devolutiva_negativa';
export type EffortLevel = 'low' | 'medium' | 'high';
export type ProviderId =
  | 'agy'
  | 'codex'
  | 'claude'
  | 'gemini_api'
  | 'openai_api'
  | 'anthropic_api';
export type TabId = 'score' | 'gaps' | 'curriculo' | 'cover' | 'vaga';

export const APPLICATION_STATUS_ORDER: ApplicationStatus[] = [
  'salva',
  'aplicada',
  'testes',
  'entrevista',
  'devolutiva_positiva',
  'devolutiva_negativa',
];

export const APPLICATION_STATUS_META: Record<
  ApplicationStatus,
  {
    label: string;
    shortLabel: string;
    badgeClass: string;
    activeBtnClass: string;
  }
> = {
  salva: {
    label: 'Salva',
    shortLabel: 'Salva',
    badgeClass: 'border-slate-200 bg-slate-100 text-slate-600',
    activeBtnClass: 'border-slate-500 bg-slate-700 text-white',
  },
  aplicada: {
    label: 'Aplicada',
    shortLabel: 'Aplicada',
    badgeClass: 'border-blue-200 bg-blue-50 text-blue-700',
    activeBtnClass: 'border-blue-600 bg-blue-600 text-white',
  },
  testes: {
    label: 'Testes',
    shortLabel: 'Testes',
    badgeClass: 'border-violet-200 bg-violet-50 text-violet-700',
    activeBtnClass: 'border-violet-600 bg-violet-600 text-white',
  },
  entrevista: {
    label: 'Entrevista',
    shortLabel: 'Entrevista',
    badgeClass: 'border-amber-200 bg-amber-50 text-amber-700',
    activeBtnClass: 'border-amber-600 bg-amber-500 text-white',
  },
  devolutiva_positiva: {
    label: 'Devolutiva Positiva',
    shortLabel: 'Positiva',
    badgeClass: 'border-emerald-200 bg-emerald-50 text-emerald-700',
    activeBtnClass: 'border-emerald-600 bg-emerald-600 text-white',
  },
  devolutiva_negativa: {
    label: 'Devolutiva Negativa',
    shortLabel: 'Negativa',
    badgeClass: 'border-red-200 bg-red-50 text-red-700',
    activeBtnClass: 'border-red-600 bg-red-600 text-white',
  },
};

export interface RunSummary {
  run_id: string;
  created_at: string;
  updated_at: string;
  status: RunStatus;
  is_busy: boolean;
  is_initial_loading: boolean;
  has_analysis: boolean;
  progress_percent: number;
  progress_message: string;
  started_at: number | null;
  error_message: string | null;
  empresa: string;
  cargo: string;
  idioma_vaga: string;
  nota_geral: number | null;
  veredito: 'forte' | 'medio' | 'fraco' | null;
  has_resume: boolean;
  pdf_pages: number | null;
  application_status: ApplicationStatus;
  applied_at: string | null;
  application_updated_at: string | null;
  application_url: string;
  application_notes: string;
}

export interface CriterioScore {
  nome: string;
  nota: number;
  justificativa: string;
}

export interface AnaliseVaga {
  empresa: string;
  cargo: string;
  idioma_vaga: 'pt-br' | 'en';
  nota_geral: number;
  veredito: 'forte' | 'medio' | 'fraco';
  resumo_veredito: string;
  criterios: CriterioScore[];
  pontos_fortes: string[];
  gaps: string[];
  palavras_chave_vaga: string[];
}

export interface SkillGroup {
  titulo: string;
  itens: string[];
}

export interface ExperienciaItem {
  cargo: string;
  empresa: string;
  periodo_local: string;
  bullets: string[];
}

export interface FormacaoItem {
  titulo: string;
  instituicao: string;
  periodo_local: string;
}

export interface IdiomaItem {
  idioma: string;
  nivel: string;
}

export interface CurriculoAdaptado {
  idioma: 'pt-br' | 'en';
  headline_principal: string;
  headline_sub: string;
  resumo: string;
  habilidades: SkillGroup[];
  experiencias: ExperienciaItem[];
  formacao: FormacaoItem[];
  certificacoes: FormacaoItem[];
  idiomas: IdiomaItem[];
  notas_adaptacao: string[];
  cover_letter_assunto: string;
  cover_letter: string;
}

export interface AtsCoverageItem {
  term: string;
  matched: boolean;
}

export interface AtsCoverage {
  keywords: AtsCoverageItem[];
  matched: number;
  total: number;
  percent: number;
}

export interface RunDetail {
  run_id: string;
  created_at: string;
  updated_at: string;
  status: RunStatus;
  is_busy: boolean;
  is_initial_loading: boolean;
  has_analysis: boolean;
  has_resume: boolean;
  progress_percent: number;
  progress_message: string;
  started_at: number | null;
  error_message: string | null;
  label: string;
  empresa_informada: string;
  vaga_texto: string;
  analise: AnaliseVaga | null;
  curriculo: CurriculoAdaptado | null;
  ats_coverage: AtsCoverage | null;
  pdf_pages: number | null;
  exported_pdf_path: string | null;
  exported_cover_pdf_path: string | null;
  application_status: ApplicationStatus;
  applied_at: string | null;
  application_updated_at: string | null;
  application_url: string;
  application_notes: string;
}

export interface StatusPayload {
  now: number;
  has_busy: boolean;
  min_job_chars: number;
  runs: RunSummary[];
}

export interface ProviderMeta {
  id: ProviderId;
  label: string;
  short_label: string;
  kind: 'cli' | 'api';
  description: string;
  supports_usage: boolean;
  supports_effort: boolean;
  default_model: string;
  model_placeholder: string;
  model: string;
  installed?: boolean;
  api_key_configured?: boolean;
  api_key_source?: 'ui' | 'env' | 'none';
  api_key_hint?: string;
  ready: boolean;
}

export interface ApiKeyInfo {
  configured: boolean;
  source: 'ui' | 'env' | 'none';
  hint: string;
}

export interface PreferencesData {
  ai_provider: ProviderId;
  ai_provider_label: string;
  ai_provider_short: string;
  ai_provider_kind: 'cli' | 'api';
  supports_usage: boolean;
  supports_effort: boolean;
  score_effort: EffortLevel;
  tailor_effort: EffortLevel;
  score_model: string;
  tailor_model: string;
  models: {
    agy_model: string;
    codex_model: string;
    claude_model: string;
    gemini_api_model: string;
    openai_api_model: string;
    anthropic_api_model: string;
  };
  openai_base_url: string;
  cli_availability: Record<'agy' | 'codex' | 'claude', boolean>;
  api_keys: Record<'gemini_api' | 'openai_api' | 'anthropic_api', ApiKeyInfo>;
  providers: ProviderMeta[];
  profile_dir: string;
  profile_valid: boolean;
  profile_missing: string[];
  pdf_output_dir: string;
  folders_ready: boolean;
}

export interface UsageBucket {
  id: string;
  window: string;
  label: string;
  remaining_percent: number;
  reset_time: string;
}

export interface UsageGroup {
  name: string;
  description: string;
  buckets: UsageBucket[];
}

export interface UsageData {
  fetched_at: number;
  groups: UsageGroup[];
}
