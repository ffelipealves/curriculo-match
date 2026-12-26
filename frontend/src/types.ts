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
    badgeClass: 'border-line bg-surface-tint text-muted',
    activeBtnClass: 'border-ink bg-ink text-ground',
  },
  aplicada: {
    label: 'Aplicada',
    shortLabel: 'Aplicada',
    badgeClass: 'border-indigo-border bg-indigo-soft text-indigo-ink',
    activeBtnClass: 'border-indigo-ink bg-indigo-ink text-white',
  },
  testes: {
    label: 'Testes',
    shortLabel: 'Testes',
    badgeClass: 'border-[#D7CBE8] bg-[#F4EFFB] text-[#5B3D85]',
    activeBtnClass: 'border-[#5B3D85] bg-[#5B3D85] text-white',
  },
  entrevista: {
    label: 'Entrevista',
    shortLabel: 'Entrevista',
    badgeClass: 'border-warn-border bg-warn-soft text-warn',
    activeBtnClass: 'border-brand-action bg-brand-action text-white',
  },
  devolutiva_positiva: {
    label: 'Devolutiva Positiva',
    shortLabel: 'Positiva',
    badgeClass: 'border-ok-border bg-ok-soft text-ok',
    activeBtnClass: 'border-ok bg-ok text-white',
  },
  devolutiva_negativa: {
    label: 'Devolutiva Negativa',
    shortLabel: 'Negativa',
    badgeClass: 'border-danger-border bg-danger-soft text-danger',
    activeBtnClass: 'border-danger bg-danger text-white',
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
