import { useCallback, useEffect, useId, useLayoutEffect, useRef, useState, type MouseEvent, type ReactNode } from 'react';
import type { AskResponse, Source } from '../types';
import { t, type Lang } from '../i18n';
import { SourceCard, citationNumber } from './SourceCard';
import { TypedText } from './TypedText';
import { ConflictTimeline } from './ConflictTimeline';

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

const INLINE_RE = /(\*\*[^*\n]+\*\*|\[\d+\])/g;

// While the answer is typing out, show it without markdown markers (no flashing asterisks).
const plainForTyping = (text: string) =>
  text
    .replace(/\*\*([^*\n]+)\*\*/g, '$1')
    .replace(/^\s*#{1,6}\s+/gm, '')
    .replace(/^\s*[-*]\s+/gm, '• ');

// `lang` = current UI language (labels); `askedLang` = language the question was asked in.
type Props = {
  response: AskResponse;
  lang: Lang;
  askedLang: Lang;
  // called once the answer AND its receipts are on screen (parent scrolls them into view)
  onComplete?: () => void;
  // offered only on the latest answer: passenger supplies a fact the answer asked for
  onFlightDate?: (isoDate: string) => void;
  // passenger-board receipts switch to the Observations tab
  onOpenCommunity?: (airport: string) => void;
  // opens the "show to staff" card for this answer
  onShowStaff?: () => void;
};

export function AnswerBubble({ response, lang, askedLang, onComplete, onFlightDate, onOpenCommunity, onShowStaff }: Props) {
  const [typed, setTyped] = useState(false);
  const onDone = useCallback(() => setTyped(true), []);
  const [active, setActive] = useState<number | null>(null);
  // the one [n] element under the pointer/focus; lines are drawn only from it
  const [lineFrom, setLineFrom] = useState<HTMLElement | null>(null);
  const [lines, setLines] = useState<string[]>([]);
  const [followDate, setFollowDate] = useState('');

  useEffect(() => {
    if (typed) onComplete?.();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [typed]);

  const uid = useId().replace(/:/g, '');
  const boxRef = useRef<HTMLDivElement>(null);
  const cards = useRef(new Map<number, HTMLElement>());

  const sources = Array.isArray(response.sources) ? response.sources : [];
  const status = response.status ?? 'answered';
  const guarded = status === 'refused' || Boolean(response.guard);
  const newer = status === 'conflict' ? newerIds(sources) : new Set<string>();
  const officialCount = sources.filter((s) => s.authority === 'official').length;
  const byNumber = new Map(sources.map((s, i) => [citationNumber(s.id, i), s]));
  const cardId = (n: number) => `${uid}-src-${n}`;

  // One connector: from the [n] under the pointer to receipt n. Hovering a
  // receipt only highlights its citations — no lines, so it never becomes a web.
  const measure = useCallback(() => {
    const box = boxRef.current;
    const card = active != null ? cards.current.get(active) : undefined;
    if (!box || !card || !lineFrom) {
      setLines([]);
      return;
    }
    const b = box.getBoundingClientRect();
    const c = card.getBoundingClientRect();
    const r = lineFrom.getBoundingClientRect();
    const x1 = r.left - b.left + r.width / 2;
    const y1 = r.bottom - b.top + 1;
    const x2 = c.left - b.left + 22;
    const y2 = c.top - b.top - 3;
    const dy = Math.max(24, (y2 - y1) / 2);
    setLines([`M ${x1} ${y1} C ${x1} ${y1 + dy}, ${x2} ${y2 - dy}, ${x2} ${y2}`]);
  }, [active, lineFrom]);

  useLayoutEffect(measure, [measure, typed]);
  useEffect(() => {
    if (active == null) return;
    window.addEventListener('resize', measure);
    return () => window.removeEventListener('resize', measure);
  }, [active, measure]);

  const fromCite = (n: number) => (e: { currentTarget: HTMLElement }) => {
    setActive(n);
    setLineFrom(e.currentTarget);
  };
  const clearCite = () => {
    setActive(null);
    setLineFrom(null);
  };
  const fromCard = (n: number | null) => {
    setActive(n);
    setLineFrom(null);
  };

  function jumpTo(e: MouseEvent, n: number) {
    const card = cards.current.get(n);
    if (!card) return;
    e.preventDefault();
    const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    // Bring the receipt into view inside the chat pane only (never scroll the window).
    const pane = card.closest('.chat-scroll');
    if (pane) {
      const c = card.getBoundingClientRect();
      const p = pane.getBoundingClientRect();
      const delta = c.bottom > p.bottom ? c.bottom - p.bottom + 12 : c.top < p.top ? c.top - p.top - 12 : 0;
      if (delta) pane.scrollBy({ top: delta, behavior: reduce ? 'auto' : 'smooth' });
    }
    card.focus({ preventScroll: true });
  }

  // A [n] citation as a link to its receipt (only when that receipt exists).
  function citeLink(part: string, n: number, key: string): ReactNode {
    const source = byNumber.get(n);
    if (!source) return part;
    return (
      <a
        key={key}
        className={active === n ? 'cite is-active' : 'cite'}
        href={`#${cardId(n)}`}
        data-cite={n}
        aria-label={`${t(lang, 'sourceN')} ${n}: ${source.title}`}
        onMouseEnter={fromCite(n)}
        onMouseLeave={clearCite}
        onFocus={fromCite(n)}
        onBlur={clearCite}
        onClick={(e) => jumpTo(e, n)}
      >
        {part}
      </a>
    );
  }

  // Inline formatting: **bold** and [n] citations. Plain React text — never HTML.
  function inline(text: string, key: string): ReactNode[] {
    return text.split(INLINE_RE).map((part, i) => {
      const k = `${key}.${i}`;
      const bold = part.match(/^\*\*([^*\n]+)\*\*$/);
      if (bold) return <strong key={k}>{inline(bold[1], k)}</strong>;
      const cite = part.match(/^\[(\d+)\]$/);
      if (cite) return citeLink(part, Number(cite[1]), k);
      return part;
    });
  }

  // Block formatting the model uses: paragraphs, "- " / "1. " lists, "### " headings.
  // Only the presentation changes — every word of the answer stays as sent.
  function formattedAnswer(text: string): ReactNode[] {
    const out: ReactNode[] = [];
    let para: string[] = [];
    let list: { ordered: boolean; items: string[] } | null = null;
    const flushPara = () => {
      if (!para.length) return;
      const k = `p${out.length}`;
      out.push(
        <p key={k}>
          {para.flatMap((line, i) => (i ? [<br key={`${k}br${i}`} />, ...inline(line, `${k}.${i}`)] : inline(line, `${k}.${i}`)))}
        </p>,
      );
      para = [];
    };
    const flushList = () => {
      if (!list) return;
      const k = `l${out.length}`;
      const items = list.items.map((it, i) => <li key={`${k}.${i}`}>{inline(it, `${k}.${i}`)}</li>);
      out.push(list.ordered ? <ol key={k}>{items}</ol> : <ul key={k}>{items}</ul>);
      list = null;
    };
    for (const raw of text.split(/\r?\n/)) {
      const line = raw.trimEnd();
      const bullet = line.match(/^\s*[-*•]\s+(.*)$/);
      const numbered = line.match(/^\s*\d+[.)]\s+(.*)$/);
      const heading = line.match(/^\s*#{1,6}\s+(.*)$/);
      if (!line.trim()) {
        flushPara();
        flushList();
      } else if (bullet || numbered) {
        flushPara();
        const ordered = Boolean(numbered);
        if (list && list.ordered !== ordered) flushList();
        if (!list) list = { ordered, items: [] };
        list.items.push((bullet ?? numbered)![1]);
      } else if (heading) {
        flushPara();
        flushList();
        const k = `h${out.length}`;
        out.push(
          <p key={k} className="answer-h">
            <strong>{inline(heading[1], k)}</strong>
          </p>,
        );
      } else {
        flushList();
        para.push(line);
      }
    }
    flushPara();
    flushList();
    return out;
  }

  return (
    <div className={`answer status-${status}`} ref={boxRef}>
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
      {/* Answered: the verdict line too — a count of the receipts the backend sent, nothing more. */}
      {status === 'answered' && !guarded && sources.length > 0 && (
        <div className="banner banner-answered">
          <p className="banner-title">
            <span aria-hidden="true">✔ </span>
            {t(lang, 'answeredTitle').replace('{n}', String(sources.length))}
            {officialCount > 0 && <> · {t(lang, 'answeredOfficial').replace('{k}', String(officialCount))}</>}
          </p>
          <p className="banner-hint">{t(lang, 'answeredHint')}</p>
        </div>
      )}
      {status === 'conflict' && (
        <div className="banner banner-conflict">
          <p className="banner-title">
            <span aria-hidden="true">⇄ </span>
            {t(lang, 'conflictTitle')}
          </p>
          {/* Only claim "the newer one is marked" when dates actually allow it. */}
          <p className="banner-hint">{t(lang, newer.size > 0 ? 'conflictHint' : 'conflictHintUndated')}</p>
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
      {/* Coverage: the backend's own specific note when sent (verbatim), else a neutral generic line. */}
      {response.coverage === 'partial' && status !== 'unknown' && (
        <p className="coverage-note">
          <span aria-hidden="true">◔ </span>
          {response.coverage_note ? (
            <span lang={response.lang ?? askedLang}>{response.coverage_note}</span>
          ) : (
            t(lang, 'coveragePartial')
          )}
        </p>
      )}

      {/* `answer` is rendered verbatim — never translated or reworded client-side. */}
      <div className={typed ? 'answer-text' : 'answer-text is-typing'} lang={response.lang ?? askedLang}>
        {typed ? formattedAnswer(response.answer) : <TypedText text={plainForTyping(response.answer)} onDone={onDone} />}
      </div>

      {/* The answer asked for the flight date → answer it inline, no typing needed. */}
      {typed && onFlightDate && response.ask_for?.includes('flight_date') && (
        <form
          className="follow-up"
          onSubmit={(e) => {
            e.preventDefault();
            if (followDate) onFlightDate(followDate);
          }}
        >
          <label htmlFor={`${uid}-date`}>
            <span aria-hidden="true">✈ </span>
            {t(lang, 'followUpDate')}
          </label>
          <input id={`${uid}-date`} type="date" value={followDate} onChange={(e) => setFollowDate(e.target.value)} />
          <button type="submit" disabled={!followDate}>
            {t(lang, 'followUpSend')}
          </button>
        </form>
      )}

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
              {t(lang, 'sources')} · {sources.length}
            </h3>
            {status === 'conflict' && (
              <ConflictTimeline sources={sources} newer={newer} lang={lang} active={active} onHover={fromCard} />
            )}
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
                {sources.map((s, i) => {
                  const n = citationNumber(s.id, i);
                  return (
                    <SourceCard
                      key={s.id ?? i}
                      source={s}
                      index={i}
                      lang={lang}
                      newer={newer.has(s.id)}
                      domId={cardId(n)}
                      active={active === n}
                      onHover={fromCard}
                      onOpenCommunity={onOpenCommunity}
                      cardRef={(el) => {
                        if (el) cards.current.set(n, el);
                        else cards.current.delete(n);
                      }}
                    />
                  );
                })}
              </div>
            )}
          </section>

          {/* A card to turn towards staff — not for refusals (nothing to ask staff for). */}
          {onShowStaff && status !== 'refused' && (
            <button type="button" className="staff-open" onClick={onShowStaff}>
              <span aria-hidden="true">🗣 </span>
              {t(lang, 'staffButton')}
            </button>
          )}
        </>
      )}

      {/* Connector lines between [n] and its receipt — decorative, the link itself is the accessible path. */}
      {lines.length > 0 && (
        <svg className="cite-lines" aria-hidden="true">
          {lines.map((d, i) => (
            <path key={i} d={d} />
          ))}
        </svg>
      )}
    </div>
  );
}
