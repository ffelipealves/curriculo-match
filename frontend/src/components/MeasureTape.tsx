interface HeroMeasureTapeProps {
  score: number;
  veredito: 'forte' | 'medio' | 'fraco';
}

export function HeroMeasureTape({ score, veredito }: HeroMeasureTapeProps) {
  const clamped = Math.max(0, Math.min(100, score));
  const toneLabel =
    veredito === 'forte'
      ? 'acima do corte forte'
      : veredito === 'medio'
        ? 'faixa intermediária'
        : 'abaixo da faixa recomendada';

  return (
    <div className="mt-4">
      <div className="measure-tape" aria-hidden="true">
        <div
          className="pointer-events-none absolute inset-y-0 z-[3] w-[1.5px] bg-ink/45"
          style={{ left: '75%' }}
        />
        <div
          className="measure-tape-fill"
          style={{ width: `${Math.max(2, clamped)}%` }}
        />
      </div>
      <div
        className="relative mt-1.5 h-4 select-none text-[0.7rem] text-muted"
        aria-hidden="true"
      >
        <span className="font-measure absolute left-0 top-0">0</span>
        <span className="font-measure absolute left-[25%] top-0 hidden -translate-x-1/2 sm:inline">
          25
        </span>
        <span className="font-measure absolute left-[50%] top-0 -translate-x-1/2">50</span>
        <span className="font-measure absolute left-[75%] top-0 -translate-x-1/2 font-semibold text-ink">
          75
        </span>
        <span className="absolute left-[75%] top-0 ml-3 hidden whitespace-nowrap font-medium text-muted sm:inline">
          corte forte
        </span>
        <span className="font-measure absolute right-0 top-0">100</span>
      </div>
      <span className="sr-only">
        Score {score} de 100, {toneLabel}
      </span>
    </div>
  );
}

interface CriterionMeasureCardProps {
  name: string;
  score: number;
  justification: string;
}

export function CriterionMeasureCard({
  name,
  score,
  justification,
}: CriterionMeasureCardProps) {
  const clamped = Math.max(0, Math.min(100, score));
  const scoreClass =
    clamped >= 80
      ? 'text-brand-ink'
      : clamped >= 60
        ? 'text-indigo-ink'
        : 'text-muted';
  const fillMod =
    clamped >= 80
      ? 'measure-tape-mini-fill-high'
      : clamped < 60
        ? 'measure-tape-mini-fill-low'
        : '';

  return (
    <article className="rounded-xl border border-line bg-surface p-5 shadow-[0_1px_2px_rgba(42,43,46,0.04)]">
      <div className="mb-2.5 flex items-baseline justify-between gap-3">
        <h3 className="text-[0.94rem] font-bold text-ink">{name}</h3>
        <span className={`font-measure text-[0.86rem] font-bold ${scoreClass}`}>
          {score}/100
        </span>
      </div>
      <div className="measure-tape-mini mb-3" aria-hidden="true">
        <div
          className={`measure-tape-mini-fill ${fillMod}`}
          style={{ width: `${Math.max(3, clamped)}%` }}
        />
      </div>
      <p className="max-w-[68ch] text-[0.85rem] leading-relaxed text-muted">
        {justification}
      </p>
    </article>
  );
}

interface AtsMeasureBarProps {
  percent: number;
}

export function AtsMeasureBar({ percent }: AtsMeasureBarProps) {
  const clamped = Math.max(0, Math.min(100, percent));
  return (
    <div className="measure-tape-mini mb-3" aria-hidden="true">
      <div
        className="measure-tape-mini-fill measure-tape-mini-fill-high"
        style={{ width: `${Math.max(3, clamped)}%` }}
      />
    </div>
  );
}
