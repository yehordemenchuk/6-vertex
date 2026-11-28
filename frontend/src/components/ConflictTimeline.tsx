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
// Derived purely from `last_updated`; renders nothing unless ≥ 2 distinct dates exist.
export function ConflictTimeline({ sources, newer, lang, active, onHover }: Props) {
  const points = sources
    .map((s, i) => ({ s, n: citationNumber(s.id, i), time: s.last_updated ? Date.parse(s.last_updated) : NaN }))
    .filter((p) => !Number.isNaN(p.time))
    .sort((a, b) => a.time - b.time);
  if (points.length < 2) return null;

  const min = points[0].time;
  const max = points[points.length - 1].time;
  if (max === min) return null;

  const end = Math.max(Date.now(), max);
  const pos = (time: number) => 6 + ((time - min) / (end - min)) * 88; // % along the track
  const fmt = new Intl.DateTimeFormat(lang, { year: 'numeric', month: 'short', day: 'numeric' });
  const today = new Intl.RelativeTimeFormat(lang, { numeric: 'auto' }).format(0, 'day');
  const gap = gapText(max - min, lang);

  // Spoken summary — the visual axis itself is decorative.
  const summary = `${t(lang, 'timelineLabel')}: ${points.map((p) => `[${p.n}] ${fmt.format(p.time)}`).join(', ')}; ${gap}`;

  let lastLeft = -100;
  let below = false;

  return (
    <div className="timeline" role="img" aria-label={summary}>
      <div className="timeline-track" aria-hidden="true">
        <span className="timeline-gap" style={{ left: `${pos(min)}%`, width: `${pos(max) - pos(min)}%` }}>
          <span className="timeline-gap-label">{gap}</span>
        </span>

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
            i === points.length - 1 && 'is-last',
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
    </div>
  );
}
