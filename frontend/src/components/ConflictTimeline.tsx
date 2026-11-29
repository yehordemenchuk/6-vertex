import type { Source } from '../types';
import { t, type Lang } from '../i18n';
import { citationNumber } from './SourceCard';

const DAY_MS = 86_400_000;

// How far apart two dates are, in the largest whole unit ("2 years", "5 months").
function gapText(ms: number, lang: Lang): string {
  const days = Math.floor(ms / DAY_MS);
  const [value, unit] =
    days >= 365 ? [Math.floor(days / 365.25), 'year'] : days >= 60 ? [Math.floor(days / 30.44), 'month'] : [days, 'day'];
  const d = new Intl.NumberFormat(lang, { style: 'unit', unit, unitDisplay: 'long' }).format(value);
  return t(lang, 'gapApart').replace('{d}', d);
}

type Props = {
  sources: Source[];
  newer: Set<string>;
  lang: Lang;
  active: number | null;
  onHover: (n: number | null) => void;
};

// A time axis of when each disagreeing source was last updated, ending at today.
// Derived purely from `last_updated`. Sources without a date are listed under the axis
// ("no date") instead of silently disappearing — an unknown date is part of the evidence.
export function ConflictTimeline({ sources, newer, lang, active, onHover }: Props) {
  const all = sources.map((s, i) => ({ s, n: citationNumber(s.id, i), time: s.last_updated ? Date.parse(s.last_updated) : NaN }));
  const points = all.filter((p) => !Number.isNaN(p.time)).sort((a, b) => a.time - b.time);
  const undated = all.filter((p) => Number.isNaN(p.time));
  if (sources.length < 2 || points.length === 0) return null;

  const min = points[0].time;
  const max = points[points.length - 1].time;
  const end = Math.max(Date.now(), max, min + DAY_MS);
  const pos = (time: number) => 6 + ((time - min) / (end - min)) * 88; // % along the track
  const fmt = new Intl.DateTimeFormat(lang, { year: 'numeric', month: 'short', day: 'numeric' });
  const today = new Intl.RelativeTimeFormat(lang, { numeric: 'auto' }).format(0, 'day');
  const gap = max > min ? gapText(max - min, lang) : '';
  const undatedRefs = undated.map((p) => `[${p.n}]`).join(' ');

  // Spoken summary — the visual axis itself is decorative.
  const summary = [
    `${t(lang, 'timelineLabel')}: ${points.map((p) => `[${p.n}] ${fmt.format(p.time)}`).join(', ')}`,
    gap,
    undated.length ? `${undatedRefs} ${t(lang, 'timelineUndated')}` : '',
  ]
    .filter(Boolean)
    .join('; ');

  let lastLeft = -100;
  let below = false;

  return (
    <div className="timeline" role="img" aria-label={summary}>
      <div className="timeline-track" aria-hidden="true">
        {gap && (
          <span className="timeline-gap" style={{ left: `${pos(min)}%`, width: `${pos(max) - pos(min)}%` }}>
            <span className="timeline-gap-label">{gap}</span>
          </span>
        )}

        {points.map((p, i) => {
          const left = pos(p.time);
          below = left - lastLeft < 18 ? !below : false; // flip labels when markers crowd
          lastLeft = left;
          const isNewer = newer.has(p.s.id);
          const cls = [
            'timeline-point',
            isNewer && 'is-newer',
            active === p.n && 'is-active',
            below && 'is-below',
            i === 0 && 'is-first', // labels anchored inward at the edges
            i === points.length - 1 && points.length > 1 && 'is-last', // a single point anchors like the first
          ]
            .filter(Boolean)
            .join(' ');
          return (
            <span
              key={p.s.id ?? p.n}
              className={cls}
              style={{ left: `${left}%` }}
              onMouseEnter={() => onHover(p.n)}
              onMouseLeave={() => onHover(null)}
            >
              <span className="timeline-dot" />
              <span className="timeline-label">
                <b>[{p.n}]</b> {fmt.format(p.time)}
                {isNewer && <span className="timeline-newer"> ▲ {t(lang, 'newer')}</span>}
              </span>
            </span>
          );
        })}

        <span className="timeline-today" style={{ left: `${pos(end)}%` }}>
          <span className="timeline-today-label">{today}</span>
        </span>
      </div>
      {undated.length > 0 && (
        <p className="timeline-undated" aria-hidden="true">
          {undated.map((p) => (
            <b key={p.s.id ?? p.n} className={active === p.n ? 'is-active' : undefined} onMouseEnter={() => onHover(p.n)} onMouseLeave={() => onHover(null)}>
              [{p.n}]
            </b>
          ))}{' '}
          {t(lang, 'timelineUndated')}
        </p>
      )}
    </div>
  );
}
