import { t, type Lang, type StringKey } from '../i18n';
import { CONFIDENCE } from './SourceCard';

// Shown before the first question: explains every marker on a source card,
// using the same visual elements as the cards themselves.
const TRUST: { level: 'high' | 'medium' | 'low'; desc: StringKey }[] = [
  { level: 'high', desc: 'legendHigh' },
  { level: 'medium', desc: 'legendMedium' },
  { level: 'low', desc: 'legendLow' },
];

// Open on wide screens; on a phone it starts as one line so the chat keeps the space.
// (It explains the markers — the receipts themselves are never collapsed.)
function startsOpen(): boolean {
  try {
    return window.matchMedia('(min-width: 700px)').matches;
  } catch {
    return true;
  }
}

export function ReceiptLegend({ lang }: { lang: Lang }) {
  return (
    <details className="legend" open={startsOpen()}>
      <summary className="legend-title">
        <h2 id="legend-title">{t(lang, 'legendTitle')}</h2>
      </summary>
      <dl className="legend-list">
        <div>
          <dt>
            <span className="source-no">[1]</span>
          </dt>
          <dd>{t(lang, 'legendNumber')}</dd>
        </div>
        <div>
          <dt className="legend-mono">{t(lang, 'lastUpdated')}</dt>
          <dd>{t(lang, 'legendDate')}</dd>
        </div>
        <div>
          <dt className="legend-mono">{t(lang, 'docDate')}</dt>
          <dd>{t(lang, 'legendDocDate')}</dd>
        </div>
        {TRUST.map(({ level, desc }) => (
          <div key={level}>
            <dt className={`trust trust-${level}`}>
              <span className="trust-light" aria-hidden="true">
                {CONFIDENCE[level].icon}
              </span>
              {t(lang, CONFIDENCE[level].key)}
            </dt>
            <dd>{t(lang, desc)}</dd>
          </div>
        ))}
        <div>
          <dt>
            <span className="badge-official">
              <span aria-hidden="true">✔ </span>
              {t(lang, 'official')}
            </span>
          </dt>
          <dd>{t(lang, 'legendOfficial')}</dd>
        </div>
        <div>
          <dt>
            <span className="badge-newer">
              <span aria-hidden="true">▲ </span>
              {t(lang, 'newer')}
            </span>
          </dt>
          <dd>{t(lang, 'legendNewer')}</dd>
        </div>
        <div>
          <dt className="stale">
            <span aria-hidden="true">⚠ </span>
            {t(lang, 'mayBeOutdated')}
          </dt>
          <dd>{t(lang, 'legendOutdated')}</dd>
        </div>
      </dl>
    </details>
  );
}
