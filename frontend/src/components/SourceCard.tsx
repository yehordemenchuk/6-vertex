import type { Source } from '../types';
import { t, type Lang, type StringKey } from '../i18n';

// Trust light: colour is always paired with a distinct shape AND a text label.
const CONFIDENCE: Record<string, { key: StringKey; icon: string }> = {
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

// The receipt number must match the inline citation [n] in the answer text.
// Backend ids end in that number (chat adapter: "src-1", mocks: "1"); otherwise use list order.
function citationNumber(id: string | undefined, index: number): number {
  const m = id?.match(/(\d+)$/);
  return m ? Number(m[1]) : index + 1;
}

type Props = { source: Source; index: number; lang: Lang; newer?: boolean };

export function SourceCard({ source, index, lang, newer = false }: Props) {
  const href = safeUrl(source.url);
  const conf = source.confidence ? CONFIDENCE[source.confidence] : undefined;
  const date = formatDate(source.last_updated, lang);
  const cls = ['source-card', source.authority === 'official' && 'is-official', newer && 'is-newer']
    .filter(Boolean)
    .join(' ');

  return (
    <article className={cls}>
      <span className="source-no" aria-hidden="true">
        [{citationNumber(source.id, index)}]
      </span>
      <header className="source-head">
        <h4 className="source-title">
          {href ? (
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
        {newer && (
          <span className="badge-newer">
            <span aria-hidden="true">▲ </span>
            {t(lang, 'newer')}
          </span>
        )}
      </header>

      <dl className="source-meta">
        <div>
          <dt>{t(lang, 'lastUpdated')}</dt>
          <dd>
            {date ? (
              <time dateTime={source.last_updated}>{date}</time>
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

      <p className={`trust trust-${conf ? source.confidence : 'unknown'}`}>
        <span className="trust-light" aria-hidden="true">
          {conf?.icon ?? '?'}
        </span>
        {t(lang, conf?.key ?? 'confidenceUnknown')}
      </p>
    </article>
  );
}
