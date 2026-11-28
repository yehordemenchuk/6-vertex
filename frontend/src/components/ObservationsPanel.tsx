import { useCallback, useEffect, useId, useRef, useState, type FormEvent } from 'react';
import { AIRPORT_RE, ApiError, getCommunity, postCommunity } from '../api';
import type { CommunityPost } from '../types';
import { t, type Lang, type StringKey } from '../i18n';

// Passenger observations board: short, unverified reports shared by everyone
// at an airport (queues, crowds, taxi sharing). Clearly marked as NOT official.

const MAX_LEN = 500;
const POLL_MS = 45_000;
const SUGGESTED_AIRPORTS = ['KSC', 'BTS'];

const TEMPLATES: { label: StringKey; text: StringKey }[] = [
  { label: 'obsTplQueueLabel', text: 'obsTplQueue' },
  { label: 'obsTplTaxiLabel', text: 'obsTplTaxi' },
];

function relative(iso: string, lang: Lang): string {
  const ms = Date.now() - Date.parse(iso);
  if (Number.isNaN(ms)) return iso;
  const rtf = new Intl.RelativeTimeFormat(lang, { numeric: 'auto' });
  const min = Math.round(ms / 60_000);
  if (Math.abs(min) < 60) return rtf.format(-min, 'minute');
  const h = Math.floor(min / 60);
  if (Math.abs(h) < 24) return rtf.format(-h, 'hour');
  return rtf.format(-Math.floor(h / 24), 'day');
}

function exact(iso: string, lang: Lang): string {
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? iso
    : new Intl.DateTimeFormat(lang, { dateStyle: 'medium', timeStyle: 'short' }).format(d);
}

type Props = {
  lang: Lang;
  airport: string;
  onAirportChange: (code: string) => void;
  active: boolean; // poll only while the tab is visible
  // Text to put into the form (e.g. from the timeline's "Report what you see"); n changes on every request.
  prefill?: { text: string; n: number } | null;
};

export function ObservationsPanel({ lang, airport, onAirportChange, active, prefill }: Props) {
  const uid = useId().replace(/:/g, '');
  const [code, setCode] = useState(airport);
  const [posts, setPosts] = useState<CommunityPost[]>([]);
  const [loading, setLoading] = useState(false);
  const [loadError, setLoadError] = useState(false);
  const [text, setText] = useState('');
  const [sending, setSending] = useState(false);
  const [sendError, setSendError] = useState('');
  const [sent, setSent] = useState(false);
  const [, tick] = useState(0); // re-render so "x min ago" stays current
  const textRef = useRef<HTMLTextAreaElement>(null);

  // Textarea grows with the text (2 lines when empty, capped), shrinks back after posting.
  // Measured only while the tab is visible: a hidden element reports height 0.
  useEffect(() => {
    const el = textRef.current;
    if (!el || !active) return;
    el.style.height = 'auto';
    if (el.scrollHeight > 0) el.style.height = `${Math.min(el.scrollHeight + 2, 160)}px`;
  }, [text, active]);

  // Prefilled report: put the text in, cursor where the passenger fills in the number.
  useEffect(() => {
    if (!prefill?.text) return;
    setText(prefill.text);
    setSent(false);
    requestAnimationFrame(() => {
      const el = textRef.current;
      if (!el) return;
      const at = Math.max(prefill.text.indexOf('~') + 1, prefill.text.indexOf('…'));
      el.focus();
      if (at > 0) el.setSelectionRange(at, at);
    });
  }, [prefill?.n]); // eslint-disable-line react-hooks/exhaustive-deps

  // Parent can switch the airport (e.g. a chat receipt for another airport).
  useEffect(() => setCode(airport), [airport]);

  const valid = AIRPORT_RE.test(code);

  const load = useCallback(async () => {
    if (!AIRPORT_RE.test(airport)) return;
    setLoading(true);
    try {
      setPosts(await getCommunity(airport));
      setLoadError(false);
    } catch (err) {
      console.error(err);
      setLoadError(true);
    } finally {
      setLoading(false);
    }
  }, [airport]);

  useEffect(() => {
    if (!active) return;
    void load();
    const id = setInterval(() => {
      void load();
      tick((n) => n + 1);
    }, POLL_MS);
    return () => clearInterval(id);
  }, [active, load]);

  function commitAirport() {
    const next = code.trim().toUpperCase();
    setCode(next);
    if (AIRPORT_RE.test(next) && next !== airport) onAirportChange(next);
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    const body = text.trim();
    if (!body || !valid || sending) return;
    setSending(true);
    setSendError('');
    setSent(false);
    try {
      await postCommunity({ text: body, airport });
      setText('');
      setSent(true);
      await load();
    } catch (err) {
      // Show the backend's own message (e.g. validation) — never a fake success.
      setSendError(err instanceof ApiError ? err.message : t(lang, 'networkError'));
    } finally {
      setSending(false);
    }
  }

  function applyTemplate(key: StringKey) {
    const value = t(lang, key);
    setText(value);
    setSent(false);
    // Put the cursor where the passenger fills in the number/time.
    requestAnimationFrame(() => {
      const el = textRef.current;
      if (!el) return;
      const at = Math.max(value.indexOf('~') + 1, value.indexOf('…'));
      el.focus();
      if (at > 0) el.setSelectionRange(at, at);
    });
  }

  return (
    <section className="obs" aria-labelledby={`${uid}-title`}>
      <h2 id={`${uid}-title`} className="sr-only">
        {t(lang, 'tabObservations')}
      </h2>

      <div className="obs-toolbar">
        <label className="obs-airport" htmlFor={`${uid}-airport`}>
          <span>{t(lang, 'obsAirport')}</span>
          <input
            id={`${uid}-airport`}
            value={code}
            list={`${uid}-airports`}
            maxLength={3}
            autoComplete="off"
            spellCheck={false}
            aria-invalid={!valid}
            aria-describedby={valid ? undefined : `${uid}-airport-err`}
            onChange={(e) => setCode(e.target.value.toUpperCase())}
            onBlur={commitAirport}
            onKeyDown={(e) => {
              if (e.key === 'Enter') {
                e.preventDefault();
                commitAirport();
              }
            }}
          />
          <datalist id={`${uid}-airports`}>
            {SUGGESTED_AIRPORTS.map((a) => (
              <option key={a} value={a} />
            ))}
          </datalist>
        </label>
        <button
          type="button"
          className="obs-refresh"
          onClick={() => void load()}
          disabled={loading || !valid}
          title={t(lang, 'obsRefresh')}
        >
          <span aria-hidden="true">↻</span>
          {/* text hidden visually on phones (icon button), always read by screen readers */}
          <span className="obs-refresh-text"> {t(lang, 'obsRefresh')}</span>
        </button>
      </div>
      {!valid && (
        <p id={`${uid}-airport-err`} className="obs-error" role="alert">
          {t(lang, 'obsAirportInvalid')}
        </p>
      )}

      <p className="obs-unverified" role="note">
        <span aria-hidden="true">◌ </span>
        {t(lang, 'obsUnverified')}
      </p>

      <h3 className="sources-heading">
        {t(lang, 'obsFeed')} · {airport}
      </h3>
      <div aria-live="polite" aria-busy={loading}>
        {loadError ? (
          <p className="obs-error" role="alert">
            <span aria-hidden="true">⚡ </span>
            {t(lang, 'obsLoadError')}
          </p>
        ) : posts.length === 0 ? (
          <p className="muted">{loading ? t(lang, 'obsLoading') : t(lang, 'obsEmpty').replace('{airport}', airport)}</p>
        ) : (
          <ol className="obs-feed">
            {posts.map((p, i) => (
              <li key={`${p.posted_at}-${i}`} className="obs-post">
                {/* User text rendered as plain text, never as HTML. */}
                <p className="obs-text">{p.text}</p>
                <p className="obs-meta">
                  <span className="obs-badge">{t(lang, 'unverifiedBadge')}</span>
                  <time dateTime={p.posted_at} title={exact(p.posted_at, lang)}>
                    {relative(p.posted_at, lang)}
                  </time>
                </p>
              </li>
            ))}
          </ol>
        )}
      </div>

      <form className="obs-form" onSubmit={submit}>
        <div className="obs-templates" role="group" aria-label={t(lang, 'obsTemplates')}>
          {TEMPLATES.map((tpl) => (
            <button key={tpl.text} type="button" className="chip" onClick={() => applyTemplate(tpl.text)}>
              {t(lang, tpl.label)}
            </button>
          ))}
        </div>
        <label htmlFor={`${uid}-text`} className="sr-only">
          {t(lang, 'obsTextLabel')}
        </label>
        <textarea
          id={`${uid}-text`}
          ref={textRef}
          value={text}
          maxLength={MAX_LEN}
          rows={2}
          placeholder={t(lang, 'obsPlaceholder')}
          aria-describedby={`${uid}-count ${uid}-privacy`}
          onChange={(e) => {
            setText(e.target.value);
            setSent(false);
          }}
        />
        <div className="obs-form-row">
          <span id={`${uid}-count`} className="obs-count" aria-live="polite">
            {text.length}/{MAX_LEN}
          </span>
          <button type="submit" disabled={sending || !valid || !text.trim()}>
            {t(lang, 'obsSend')}
          </button>
        </div>
        {sendError && (
          <p className="obs-error" role="alert">
            <span aria-hidden="true">⚡ </span>
            {sendError}
          </p>
        )}
        {sent && (
          <p className="obs-sent" role="status">
            <span aria-hidden="true">✔ </span>
            {t(lang, 'obsPosted')}
          </p>
        )}
        {/* Always visible: everyone sees these posts, nothing is verified. */}
        <p id={`${uid}-privacy`} className="obs-privacy">
          <span aria-hidden="true">⚠ </span>
          {t(lang, 'obsPrivacy')}
        </p>
      </form>
    </section>
  );
}
