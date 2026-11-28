import type { AskResponse } from '../types';
import { t, type Lang } from '../i18n';
import { SourceCard } from './SourceCard';

// The answer and its sources are one unit: never rendered apart,
// sources always visible (no accordion).
export function AnswerBubble({ response, lang }: { response: AskResponse; lang: Lang }) {
  const sources = Array.isArray(response.sources) ? response.sources : [];
  return (
    <div className="answer">
      {/* `answer` is rendered verbatim — never translated or reworded client-side. */}
      <p className="answer-text" lang={response.lang ?? lang}>
        {response.answer}
      </p>

      <section className="sources" aria-label={t(lang, 'sources')}>
        <h3 className="sources-heading">
          {t(lang, 'sources')} ({sources.length})
        </h3>
        {sources.length === 0 ? (
          <p className="no-sources" role="note">
            <span aria-hidden="true">⚠ </span>
            {t(lang, 'noSources')}
          </p>
        ) : (
          <div className="source-list">
            {sources.map((s, i) => (
              <SourceCard key={s.id ?? i} source={s} lang={lang} />
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
