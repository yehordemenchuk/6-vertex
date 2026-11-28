import type { Source } from '../types';
import { t, type Lang, type StringKey } from '../i18n';

// Trust light: colour is always paired with a distinct shape AND a text label.
export const CONFIDENCE: Record<string, { key: StringKey; icon: string }> = {
  high: { key: 'confidenceHigh', icon: '●' },
  medium: { key: 'confidenceMedium', icon: '◐' },
  low: { key: 'confidenceLow', icon: '○' },
};

// Only http(s) links are clickable — never render javascript: or data: URLs.
function safeUrl(url: string): string | null {
  try {
    const u = new URL(url);
    return u.protocol === 'http:' || u.protocol === 'https:' ? u.href : null;
  } catch {
    return null;
  }
}

function formatDate(iso: string | undefined, lang: Lang): string | null {
  if (!iso) return null;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso; // show what the backend sent rather than hide it
  return new Intl.DateTimeFormat(lang, { year: 'numeric', month: 'short', day: 'numeric' }).format(d);
}

const DAY_MS = 86_400_000;
export const STALE_DAYS = 90;

// Age of the source relative to now, in the UI language ("3 months ago").
// Display only — derived from last_updated, never altering it.
function sourceAge(iso: string | undefined, lang: Lang): { text: string; days: number } | null {
  if (!iso) return null;
  const time = Date.parse(iso);
  if (Number.isNaN(time)) return null;
  const days = Math.round((Date.now() - time) / DAY_MS);
  const rtf = new Intl.RelativeTimeFormat(lang, { numeric: 'auto' });
  const abs = Math.abs(days);
  // Round toward zero so the age is never overstated ("2.5 years" → "2 years ago").
  const whole = (n: number) => Math.sign(n) * Math.floor(Math.abs(n));
  const text =
    abs < 45
      ? rtf.format(-days, 'day')
      : abs < 365
        ? rtf.format(-whole(days / 30.44), 'month')
        : rtf.format(-whole(days / 365.25), 'year');
  return { text, days };
}

// Legal texts: their date is the date of the document, not "staleness".
// Uses the backend's `kind` when sent; otherwise recognises EU legal sources
// by URL or title. Labelled "Document date" — deliberately NOT "in force since",
// which is a different legal fact the UI must not assert.
// Unicode-aware word boundaries: JS `\b` ignores Cyrillic letters.
const LEGAL_TITLE = /(?<!\p{L})(regulation|directive|nariadenie|smernica|регламент|директива|постанова)(?!\p{L})/iu;
export function isLegal(source: Source): boolean {
  if (source.kind) return source.kind === 'legal';
  try {
    if (new URL(source.url).hostname.endsWith('eur-lex.europa.eu')) return true;
  } catch {
    /* no usable URL */
  }
  return LEGAL_TITLE.test(source.title);
}

// "May be outdated": secondary or low-confidence sources older than 90 days.
// Official sources are exempt — a 2004 regulation is old but still the law;
// the backend judges freshness of official pages in the answer itself.
function isStale(source: Source, days: number | undefined): boolean {
  if (days === undefined || days <= STALE_DAYS) return false;
  return source.authority !== 'official' || source.confidence === 'low';
}

// The receipt number must match the inline citation [n] in the answer text.
// Backend ids end in that number (chat adapter: "src-1", mocks: "1"); otherwise use list order.
export function citationNumber(id: string | undefined, index: number): number {
  const m = id?.match(/(\d+)$/);
  return m ? Number(m[1]) : index + 1;
}

type Props = {
  source: Source;
  index: number;
  lang: Lang;
  newer?: boolean;
  // citation linking (optional — the card works without it)
  domId?: string;
  active?: boolean;
  onHover?: (n: number | null) => void;
  cardRef?: (el: HTMLElement | null) => void;
  // passenger-board receipts open the Observations tab instead of navigating
  onOpenCommunity?: (airport: string) => void;
};

// A receipt that points at the passenger board: ".../community?airport=KSC" → "KSC".
export function communityAirport(url: string): string | null {
  try {
    const u = new URL(url, 'http://localhost');
    const code = u.searchParams.get('airport') ?? '';
    return u.pathname.replace(/\/+$/, '').endsWith('/community') && /^[A-Za-z]{3}$/.test(code)
      ? code.toUpperCase()
      : null;
  } catch {
    return null;
  }
}

export function SourceCard({
  source,
  index,
  lang,
  newer = false,
  domId,
  active = false,
  onHover,
  cardRef,
  onOpenCommunity,
}: Props) {
  const community = communityAirport(source.url);
  const href = community ? null : safeUrl(source.url);
  const conf = source.confidence ? CONFIDENCE[source.confidence] : undefined;
  const date = formatDate(source.last_updated, lang);
  const legal = isLegal(source);
  const age = legal ? null : sourceAge(source.last_updated, lang);
  const stale = !legal && isStale(source, age?.days);
  const n = citationNumber(source.id, index);
  const cls = [
    'source-card',
    source.authority === 'official' && 'is-official',
    newer && 'is-newer',
    active && 'is-active',
  ]
    .filter(Boolean)
    .join(' ');

  return (
    <article
      className={cls}
      id={domId}
      ref={cardRef}
      tabIndex={domId ? -1 : undefined}
      // staggered "printing" of receipts (CSS animation, disabled for reduced motion)
      style={{ animationDelay: `${index * 140}ms` }}
      onMouseEnter={onHover && (() => onHover(n))}
      onMouseLeave={onHover && (() => onHover(null))}
      onFocus={onHover && (() => onHover(n))}
      onBlur={onHover && (() => onHover(null))}
    >
      <span className="source-no" aria-hidden="true">
        [{n}]
      </span>
      <header className="source-head">
        {/* clamped to 2 lines visually; full title stays in the DOM and in the tooltip */}
        <h4 className="source-title" title={source.title}>
          {community ? (
            // Never follow the board URL: switch to the Observations tab for that airport.
            <button
              type="button"
              className="source-link-btn"
              onClick={() => onOpenCommunity?.(community)}
              disabled={!onOpenCommunity}
              aria-label={`${source.title} — ${t(lang, 'obsOpen')}`}
            >
              {source.title}
              <span aria-hidden="true"> →</span>
            </button>
          ) : href ? (
            <a href={href} target="_blank" rel="noopener noreferrer">
              {source.title}
              <span className="sr-only"> {t(lang, 'opensNewTab')}</span>
              <span aria-hidden="true"> ↗</span>
            </a>
          ) : (
            <>
              {source.title} <span className="muted">({t(lang, 'invalidLink')})</span>
            </>
          )}
        </h4>
        {source.authority === 'official' && (
          <span className="badge-official">
            <span aria-hidden="true">✔ </span>
            {t(lang, 'official')}
          </span>
        )}
        {community && (
          <span className="badge-unverified">
            <span aria-hidden="true">◌ </span>
            {t(lang, 'unverifiedBadge')}
          </span>
        )}
        {newer && (
          <span className="badge-newer">
            <span aria-hidden="true">▲ </span>
            {t(lang, 'newer')}
          </span>
        )}
      </header>

      <dl className="source-meta">
        <div>
          <dt>{t(lang, legal ? 'docDate' : 'lastUpdated')}</dt>
          <dd>
            {date ? (
              <>
                <time dateTime={source.last_updated}>{date}</time>
                {age && <span className="source-age"> · {age.text}</span>}
              </>
            ) : (
              <span className="muted">{t(lang, 'dateUnknown')}</span>
            )}
          </dd>
        </div>
        <div>
          <dt>{t(lang, 'attribution')}</dt>
          <dd>{source.attribution || <span className="muted">{t(lang, 'notProvided')}</span>}</dd>
        </div>
      </dl>
      {stale && (
        <p className="stale">
          <span aria-hidden="true">⚠ </span>
          {t(lang, 'mayBeOutdated')}
        </p>
      )}

      <p className={`trust trust-${conf ? source.confidence : 'unknown'}`}>
        <span className="trust-light" aria-hidden="true">
          {conf?.icon ?? '?'}
        </span>
        {t(lang, conf?.key ?? 'confidenceUnknown')}
      </p>
    </article>
  );
}
