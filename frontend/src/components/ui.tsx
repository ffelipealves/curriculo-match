import type { ReactNode } from 'react';

export const PANEL_CLASS =
  'rounded-xl border border-line bg-surface shadow-[0_1px_2px_rgba(42,43,46,0.04)]';

export const INPUT_CLASS =
  'rounded-lg border border-line-strong bg-ground px-3 py-2 text-[0.86rem] text-ink placeholder:text-muted-soft transition duration-150 focus:border-brand focus:bg-surface focus:outline-none disabled:opacity-60';

export const BTN_PRIMARY_CLASS =
  'inline-flex items-center justify-center gap-2 rounded-lg bg-brand-action px-4 py-2 text-[0.86rem] font-bold text-white shadow-[0_1px_2px_rgba(42,43,46,0.14)] transition duration-150 hover:bg-brand-action-hover disabled:cursor-not-allowed disabled:bg-track disabled:text-muted disabled:shadow-none';

export const BTN_INK_CLASS =
  'inline-flex items-center justify-center gap-2 rounded-lg bg-ink px-4 py-2 text-[0.86rem] font-bold text-ground transition duration-150 hover:bg-ink-hover disabled:cursor-not-allowed disabled:opacity-50';

export const BTN_SECONDARY_CLASS =
  'inline-flex items-center justify-center gap-1.5 rounded-lg border border-line-strong bg-surface px-3.5 py-2 text-[0.84rem] font-bold text-ink transition duration-150 hover:border-ink/40 hover:bg-surface-tint disabled:cursor-not-allowed disabled:opacity-50';

export const BTN_DANGER_CLASS =
  'inline-flex items-center justify-center gap-1.5 rounded-lg border border-danger-border bg-surface px-3.5 py-2 text-[0.84rem] font-bold text-danger transition duration-150 hover:bg-danger-soft disabled:cursor-not-allowed disabled:opacity-50';

export function quotaFillClass(pct: number): string {
  if (pct >= 50) return 'bg-indigo';
  if (pct >= 20) return 'bg-warn-fill';
  return 'bg-danger-fill';
}

export function verdictMeta(veredito: 'forte' | 'medio' | 'fraco' | null): {
  label: string;
  badgeClass: string;
  scorePillClass: string;
} {
  if (veredito === 'forte') {
    return {
      label: 'Forte aderência',
      badgeClass: 'border-ok-border bg-ok-soft text-ok',
      scorePillClass: 'border-ok-border bg-ok-soft text-ok',
    };
  }
  if (veredito === 'medio') {
    return {
      label: 'Aderência média',
      badgeClass: 'border-warn-border bg-warn-soft text-warn',
      scorePillClass: 'border-warn-border bg-warn-soft text-warn',
    };
  }
  return {
    label: 'Baixa aderência',
    badgeClass: 'border-danger-border bg-danger-soft text-danger',
    scorePillClass: 'border-danger-border bg-danger-soft text-danger',
  };
}

export function formatResetTime(iso: string): string {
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

export function SurfacePanel({
  children,
  className = '',
  role,
}: {
  children: ReactNode;
  className?: string;
  role?: string;
}) {
  return (
    <section role={role} className={`${PANEL_CLASS} ${className}`}>
      {children}
    </section>
  );
}
