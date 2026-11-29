import { useEffect, useState, type ReactNode } from 'react';
import type { TimelineResponse } from '../types';
import { t, type Lang, type StringKey } from '../i18n';
import { SourceCard, citationNumber } from './SourceCard';

// Personal flight timeline, read top-down:
//   1. a one-line VERDICT (what to do now),
//   2. a vertical TIME AXIS: now → security → at the gate → departure,
//   3. details (open now, transport), the collapsed list of gaps, receipts.
// Every fact keeps its receipt. A missing fact stays visible on the axis as a
// "not confirmed" node WITH AN ACTION (report the queue, ask about the flight).
// Only the passage of time since the backend answered is computed here.

const MIN = 60_000;

// "2026-11-28T20:40[+01:00]" → ms, read as a wall-clock time at the airport (no browser time zone).
function wallMs(iso?: string): number | null {
  const m = iso?.match(/^(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2})/);
  if (!m) return null;
  const ms = Date.parse(`${m[1]}T${m[2]}:00Z`);
  return Number.isNaN(ms) ? null : ms;
}
const clock = (ms: number, lang: Lang) =>
  new Intl.DateTimeFormat(lang, { hour: '2-digit', minute: '2-digit', hourCycle: 'h23', timeZone: 'UTC' }).format(ms);

function duration(minutes: number, lang: Lang): string {
  const m = Math.max(0, Math.round(minutes));
  const h = Math.floor(m / 60);
  const unit = (n: number, u: 'hour' | 'minute') =>
    new Intl.NumberFormat(lang, { style: 'unit', unit: u, unitDisplay: 'short' }).format(n);
  return h ? `${unit(h, 'hour')} ${unit(m % 60, 'minute')}` : unit(m, 'minute');
}

function ago(minutes: number, lang: Lang): string {
  const rtf = new Intl.RelativeTimeFormat(lang, { numeric: 'auto' });
  return minutes < 60 ? rtf.format(-Math.max(0, Math.round(minutes)), 'minute') : rtf.format(-Math.floor(minutes / 60), 'hour');
}

const fill = (s: string, vars: Record<string, string | number>) =>
  Object.entries(vars).reduce((acc, [k, v]) => acc.replace(`{${k}}`, String(v)), s);

const UNVERIFIED: Record<string, StringKey> = {
  departure: 'tlKeyDeparture',
  gate: 'tlKeyGate',
  gate_close: 'tlKeyGateClose',
  queue: 'tlKeyQueue',
};

type Props = {
  lang: Lang;
  data: TimelineResponse;
  fetchedAt: number;
  loading: boolean;
  onRefresh: () => void;
  onHide: () => void;
  onOpenCommunity: (airport: string) => void;
  onReportQueue: (airport: string) => void; // open the Observations board, queue template ready
  onAsk: (question: string) => void; // ask the assistant in the chat
};

export function TimelineCard({ lang, data, fetchedAt, loading, onRefresh, onHide, onOpenCommunity, onReportQueue, onAsk }: Props) {
  const [, tick] = useState(0);
  useEffect(() => {
    const id = setInterval(() => tick((n) => n + 1), 30_000); // keep the countdown current
    return () => clearInterval(id);
  }, []);

  const elapsed = (Date.now() - fetchedAt) / MIN;
  const f = data.flight;
  const airport = (f.from_iata || '').toUpperCase();
  const numbers = new Map(data.sources.map((s, i) => [s.id, citationNumber(s.id, i)]));
  const cite = (id?: string): ReactNode => {
    const n = id ? numbers.get(id) : undefined;
    return n ? (
      <a className="cite" href={`#tl-src-${n}`}>
        [{n}]
      </a>
    ) : null;
  };

  // Airport wall-clock: now (moves with real time) and departure (estimated if known).
  const nowAt = wallMs(data.now_local);
  const now = nowAt !== null ? nowAt + elapsed * MIN : null;
  const dep = wallMs(f.estimated_local ?? f.departure_local);
  const toDep =
    now !== null && dep !== null
      ? (dep - now) / MIN
      : data.minutes_to_departure !== undefined
        ? data.minutes_to_departure - elapsed
        : null;
  const departed = data.phase === 'departed' || (toDep !== null && toDep <= 0);
  const free = data.free_minutes !== undefined ? data.free_minutes - elapsed : null;
  const q = data.security_queue;

  // 1) Verdict: answers "what do I do now", not "what does the clock say".
  //    The countdown moves to the small line under it. Wording only — every number is
  //    the backend's (free_minutes, gate time) minus the time elapsed since it answered.
  const PLENTY_MIN = 60;
  let verdict: string;
  let verdictTone: 'ok' | 'warn' | 'neutral' = 'neutral';
  const subParts: string[] = [];
  if (!departed && toDep !== null) subParts.push(fill(t(lang, 'tlToDeparture'), { d: duration(toDep, lang) }));

  if (departed) {
    verdict = t(lang, 'tlDeparted');
  } else if (free !== null) {
    if (free <= 0) {
      verdict = t(lang, 'tlNoFree');
      verdictTone = 'warn';
    } else {
      verdict = fill(t(lang, free >= PLENTY_MIN ? 'tlPlenty' : 'tlTight'), { d: duration(free, lang) });
      verdictTone = free >= PLENTY_MIN ? 'ok' : 'warn';
    }
    if (data.gate) {
      subParts.push(
        q
          ? fill(t(lang, 'tlCountedQueue'), { time: data.gate.be_at_gate_local, m: q.minutes })
          : fill(t(lang, 'tlCountedNoQueue'), { time: data.gate.be_at_gate_local }),
      );
    }
  } else if (data.gate) {
    verdict = fill(t(lang, 'tlGate'), { time: data.gate.be_at_gate_local });
  } else if (dep !== null) {
    verdict = fill(t(lang, 'tlDepNoGate'), { time: clock(dep, lang) });
  } else {
    verdict = t(lang, 'tlVerdictUnknown');
    verdictTone = 'warn';
    subParts.push(t(lang, 'tlVerdictUnknownSub'));
  }
  subParts.push(fill(t(lang, 'tlUpdated'), { ago: ago(elapsed, lang) }));
  const verdictSub = subParts.join(' · ');

  // Axis spacing proportional to time, so "2 h free" looks five times longer than "30 min at the gate".
  // Each segment gets a min-height from its minutes (content can still make it taller).
  const AXIS_PX = 120; // height the whole Now → departure span may take (keeps the card on one phone screen)
  const SEG_MIN_PX = 28;
  const pxPerMin = toDep !== null && toDep > 0 ? AXIS_PX / toDep : 0;
  const segPx = (minutes?: number | null) =>
    pxPerMin && minutes && minutes > 0 ? Math.max(SEG_MIN_PX, Math.round(minutes * pxPerMin)) : undefined;
  const showFree = !departed && free !== null && free > 0 && !!data.gate;

  const route = [f.from_iata, f.to_iata].filter(Boolean).join(' → ');
  const kindKey: StringKey = f.kind === 'live' ? 'tlKindLive' : f.kind === 'schedule' ? 'tlKindSchedule' : 'tlKindUnknown';
  const gaps = data.not_confirmed.length + data.unverified.length;

  return (
    <section className="timeline-card" aria-labelledby="tl-title" aria-busy={loading}>
      {/* One row on a phone: flight · route, then two icon buttons (text labels for screen readers). */}
      <header className="tl-head">
        <h2 id="tl-title" className="section-label">
          <span aria-hidden="true">⏱ </span>
          <span className="sr-only">{t(lang, 'tlTitle')} · </span>
          <span className="tl-code">{f.number}</span>
          {route && <span className="tl-muted"> · {route}</span>}
        </h2>
        <button
          type="button"
          className="hdr-btn tl-icon-btn"
          onClick={onRefresh}
          disabled={loading}
          aria-label={t(lang, 'tlRefresh')}
          title={t(lang, 'tlRefresh')}
        >
          <span aria-hidden="true">↻</span>
        </button>
        <button type="button" className="hdr-btn tl-icon-btn" onClick={onHide} aria-label={t(lang, 'tlHide')} title={t(lang, 'tlHide')}>
          <span aria-hidden="true">✕</span>
        </button>
      </header>

      {/* 1) Verdict */}
      <div className={`tl-verdict is-${verdictTone}`} aria-live="polite">
        <p className="tl-verdict-main">{verdict}</p>
        {verdictSub && <p className="tl-verdict-sub">{verdictSub}</p>}
      </div>

      {/* 2) Time axis: now → security → gate → departure */}
      {!departed && (
        <ol className="tl-axis">
          <li className="tl-node is-now">
            <span className="tl-time">{now !== null ? clock(now, lang) : ''}</span>
            <span className="tl-dot" aria-hidden="true" />
            <span className="tl-body">
              <strong>{t(lang, 'tlNowLabel')}</strong>
            </span>
          </li>

          <li className={q ? 'tl-node is-span' : 'tl-node is-span is-missing'} style={{ minHeight: segPx(q?.minutes) }}>
            <span className="tl-time" />
            <span className="tl-dot" aria-hidden="true" />
            <span className="tl-body">
              <span className="tl-line">
                <strong>{t(lang, 'tlSecurity')}</strong>
                {/* The gap becomes an invitation: the next passenger gets the answer. */}
                {airport && (
                  <button type="button" className="tl-action" onClick={() => onReportQueue(airport)}>
                    <span aria-hidden="true">＋ </span>
                    {t(lang, 'tlReport')}
                  </button>
                )}
              </span>
              {q ? (
                <span className="tl-sub">
                  {fill(t(lang, 'tlQueueShort'), { m: q.minutes })} {cite(q.source_id)} ·{' '}
                  <span className="obs-badge">{t(lang, 'unverifiedBadge')}</span>{' '}
                  {fill(t(lang, 'tlQueueFrom'), { ago: ago(q.age_minutes + elapsed, lang) })}
                </span>
              ) : (
                <span className="tl-sub">{t(lang, 'tlNoQueue')}</span>
              )}
            </span>
          </li>

          {/* The free time, shaded and labelled: the visual payoff of the whole timeline. */}
          {showFree && (
            <li className="tl-node is-free" style={{ minHeight: segPx(free) }}>
              <span className="tl-time" />
              <span className="tl-band" aria-hidden="true" />
              <span className="tl-body">
                <strong className="tl-free-label">{fill(t(lang, 'tlFreeBlock'), { d: duration(free!, lang) })}</strong>
              </span>
            </li>
          )}

          <li className={data.gate ? 'tl-node' : 'tl-node is-missing'} style={{ minHeight: segPx(data.gate?.gate_close_minutes) }}>
            <span className="tl-time">{data.gate?.be_at_gate_local ?? '—'}</span>
            <span className="tl-dot" aria-hidden="true" />
            <span className="tl-body">
              <span className="tl-line">
                <strong>
                  {t(lang, 'tlGateLabel')}
                  {f.gate && <> · {fill(t(lang, 'tlGateNo'), { gate: f.gate })}</>}
                </strong>
                {cite(data.gate?.source_id ?? f.gate_source_id)}
              </span>
              {data.gate ? (
                <span className="tl-sub">{fill(t(lang, 'tlGateRule'), { m: data.gate.gate_close_minutes })}</span>
              ) : (
                <span className="tl-sub">
                  {t(lang, 'tlGateUnknown')}. {t(lang, 'tlGateHint')}
                </span>
              )}
            </span>
          </li>

          <li className={dep !== null ? 'tl-node' : 'tl-node is-missing'}>
            <span className="tl-time">{dep !== null ? clock(dep, lang) : '—'}</span>
            <span className="tl-dot" aria-hidden="true" />
            <span className="tl-body">
              <span className="tl-line">
                <strong>{t(lang, 'tlDepartureLabel')}</strong>
                {cite(f.source_id)}
              </span>
              <span className="tl-sub">
                {f.estimated_local && f.departure_local && f.estimated_local !== f.departure_local && (
                  <>{fill(t(lang, 'tlExpected'), { time: clock(wallMs(f.estimated_local)!, lang) })} · </>
                )}
                {t(lang, kindKey)}
              </span>
              {dep === null && (
                <button type="button" className="tl-action" onClick={() => onAsk(fill(t(lang, 'tlAskStatusQ'), { flight: f.number }))}>
                  <span aria-hidden="true">? </span>
                  {t(lang, 'tlAskStatus')}
                </button>
              )}
            </span>
          </li>
        </ol>
      )}

      {/* 3) Details */}
      {data.open_now.length > 0 && (
        <div className="tl-group">
          <h3 className="section-label">{t(lang, 'tlOpenNow')}</h3>
          <ul className="tl-list">
            {data.open_now.map((o, i) => (
              <li key={`${o.name}-${i}`}>
                <span className="tl-name">{o.name}</span> — {fill(t(lang, 'tlUntil'), { time: o.until_local })}
                {o.location !== 'unknown' && <span className="tl-muted"> · {t(lang, o.location === 'airside' ? 'tlAirside' : 'tlLandside')}</span>}
                {o.days_note && <span className="tl-muted"> · {o.days_note}</span>} {cite(o.source_id)}
              </li>
            ))}
          </ul>
        </div>
      )}

      {data.transport.length > 0 && (
        <div className="tl-group">
          <h3 className="section-label">{t(lang, 'tlTransport')}</h3>
          <ul className="tl-list">
            {data.transport.map((tr, i) => (
              <li key={`${tr.line}-${i}`}>
                <span className="tl-name">
                  {tr.mode} {tr.line}
                </span>
                {tr.destination && <> → {tr.destination}</>}
                {tr.duration_minutes !== undefined && <span className="tl-muted"> · {duration(tr.duration_minutes, lang)}</span>}
                {tr.note && <span className="tl-muted"> · {tr.note}</span>} {cite(tr.source_id)}
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Gaps: always visible, one per line (CLAUDE.md: never hide uncertainty behind a collapsed element). */}
      {gaps > 0 && (
        <section className="tl-gaps" aria-label={fill(t(lang, 'tlNotConfirmedN'), { n: gaps })}>
          <h3>
            <span aria-hidden="true">? </span>
            {fill(t(lang, 'tlNotConfirmedN'), { n: gaps })}
          </h3>
          <ul>
            {data.not_confirmed.map((g, i) => (
              <li key={`nc-${i}`}>{g}</li>
            ))}
            {data.unverified.map((k, i) => (
              <li key={`uv-${i}`}>
                {t(lang, 'tlUnverified')}: {UNVERIFIED[k] ? t(lang, UNVERIFIED[k]) : k.replace(/^(service|transport):/, '')}
              </li>
            ))}
          </ul>
        </section>
      )}

      {data.sources.length > 0 && (
        <section className="sources" aria-label={t(lang, 'sources')}>
          <h3 className="sources-heading">
            {t(lang, 'sources')} · {data.sources.length}
          </h3>
          <div className="source-list">
            {data.sources.map((s, i) => (
              <SourceCard
                key={s.id ?? i}
                source={s}
                index={i}
                lang={lang}
                domId={`tl-src-${citationNumber(s.id, i)}`}
                onOpenCommunity={onOpenCommunity}
              />
            ))}
          </div>
        </section>
      )}
    </section>
  );
}
