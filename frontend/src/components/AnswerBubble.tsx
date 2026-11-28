import { useCallback, useState } from 'react';
import type { AskResponse, Source } from '../types';
import { t, type Lang } from '../i18n';
import { SourceCard } from './SourceCard';
import { TypedText } from './TypedText';

// Which sources carry the most recent last_updated (only when dates differ).
function newerIds(sources: Source[]): Set<string> {
  const dated = sources
    .map((s) => ({ id: s.id, time: s.last_updated ? Date.parse(s.last_updated) : NaN }))
    .filter((x) => !Number.isNaN(x.time));
  if (dated.length < 2) return new Set();
  const max = Math.max(...dated.map((x) => x.time));
  const min = Math.min(...dated.map((x) => x.time));
  if (max === min) return new Set();
  return new Set(dated.filter((x) => x.time === max).map((x) => x.id));
}

// `lang` = current UI language (labels); `askedLang` = language the question was asked in.
type Props = { response: AskResponse; lang: Lang; askedLang: Lang };

export function AnswerBubble({ response, lang, askedLang }: Props) {
  const [typed, setTyped] = useState(false);
  const onDone = useCallback(() => setTyped(true), []);

  const sources = Array.isArray(response.sources) ? response.sources : [];
  const status = response.status ?? 'answered';
  const guarded = status === 'refused' || Boolean(response.guard);
  const newer = status === 'conflict' ? newerIds(sources) : new Set<string>();

  return (
    <div className={`answer status-${status}`}>
      {/* Status banners: state, not error. Icon + text, never colour alone. */}
      {guarded && (
        <div className="banner banner-guard">
          <p className="banner-title">
            <span aria-hidden="true">🛡 </span>
            {t(lang, 'refusedTitle')}
          </p>
          {status === 'refused' && <p className="banner-hint">{t(lang, 'refusedHint')}</p>}
        </div>
      )}
      {status === 'conflict' && (
        <div className="banner banner-conflict">
          <p className="banner-title">
            <span aria-hidden="true">⇄ </span>
            {t(lang, 'conflictTitle')}
          </p>
          <p className="banner-hint">{t(lang, 'conflictHint')}</p>
        </div>
      )}
      {status === 'unknown' && (
        <div className="banner banner-unknown">
          <p className="banner-title">
            <span aria-hidden="true">? </span>
            {t(lang, 'unknownTitle')}
          </p>
          <p className="banner-hint">{t(lang, 'unknownHint')}</p>
        </div>
      )}
      {response.coverage === 'partial' && status !== 'unknown' && (
        <p className="coverage-note">
          <span aria-hidden="true">◔ </span>
          {t(lang, 'coveragePartial')}
        </p>
      )}

      {/* `answer` is rendered verbatim — never translated or reworded client-side. */}
      <p className="answer-text" lang={response.lang ?? askedLang}>
        <TypedText text={response.answer} onDone={onDone} />
      </p>

      {/* Sources (and the contact) arrive together with the final answer. */}
      {typed && (
        <>
          {status === 'unknown' && response.fallback_contact && (
            <div className="fallback">
              <p className="fallback-label">{t(lang, 'whoToAsk')}</p>
              <p className="fallback-contact" lang={response.lang ?? askedLang}>
                {response.fallback_contact}
              </p>
            </div>
          )}

          <section className="sources" aria-label={t(lang, 'sources')}>
            <h3 className="sources-heading">
              {t(lang, 'sources')} ({sources.length})
            </h3>
            {sources.length === 0 ? (
              status === 'unknown' ? (
                <p className="no-sources-unknown">{t(lang, 'noSourcesUnknown')}</p>
              ) : (
                <p className="no-sources" role="note">
                  <span aria-hidden="true">⚠ </span>
                  {t(lang, 'noSources')}
                </p>
              )
            ) : (
              <div className={status === 'conflict' ? 'source-list source-list-conflict' : 'source-list'}>
                {sources.map((s, i) => (
                  <SourceCard key={s.id ?? i} source={s} index={i} lang={lang} newer={newer.has(s.id)} />
                ))}
              </div>
            )}
          </section>
        </>
      )}
    </div>
  );
}
