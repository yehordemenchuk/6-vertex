import { useEffect, useMemo, useRef, useState } from 'react';
import { staffCard } from '../api';
import type { AskResponse } from '../types';
import type { FlightPayload } from '../flight';
import { t, type Lang, type StringKey } from '../i18n';
import { isLegal } from './SourceCard';

// "Show this to staff": a large card the passenger turns towards airport staff.
// 1) The backend writes it from this chat session (POST /staff-card) — sentences
//    in the staff's language + the same sentence in the passenger's language.
// 2) If that fails or times out: fixed, pre-translated phrases from i18n.ts.
// The client never translates or rewrites anything itself. The passenger sees
// every sentence in their own language and can switch any of them off.

const PHRASES = [
  'phNoLang',
  'phAssistance',
  'phWheelchair',
  'phCancelled',
  'phDelayed',
  'phRebook',
  'phBag',
  'phRights',
  'phThanks',
] as const satisfies readonly StringKey[];
type Phrase = (typeof PHRASES)[number];

const TARGETS: Lang[] = ['sk', 'en'];

type Item = { id: string; target: string; own: string };
type Mode = 'loading' | 'chat' | 'fallback';

// Defence in depth: a card shown to staff must never claim money. The backend
// filters this too; any line that still mentions an amount is not shown.
const MONEY_RE = /€|\$|\beur(?:o|os|a|á)?\b|(?<!\p{L})(?:евро|євро|долар|доллар)/iu;

// Flight number: from "My flight", else as typed in the question ("FR4766", "W6 6158").
function flightNumber(question: string, flight?: FlightPayload): string {
  if (flight?.number) return flight.number;
  const m = question.toUpperCase().match(/\b([A-Z]{2}|[A-Z]\d|\d[A-Z])\s?(\d{1,4})\b/);
  return m ? `${m[1]} ${m[2]}` : ''; // airline code + number, as on boarding passes: "W6 6158"
}

// Regulation numbers cited by the answer's legal receipts, e.g. "261/2004" (fallback only).
function citedRegulations(response: AskResponse): string[] {
  const nums = new Set<string>();
  for (const s of response.sources ?? []) {
    if (!isLegal(s)) continue;
    const m = `${s.title} ${s.url}`.match(/\b(\d{3,4})\/(\d{4})\b|\/(\d{4})\/(\d{3,4})\//);
    if (m) nums.add(m[1] ? `${m[1]}/${m[2]}` : `${m[4]}/${m[3]}`);
  }
  return [...nums];
}

// Fallback: pre-select phrases from what the passenger already told us.
function suggest(question: string, flight: FlightPayload | undefined, regs: string[], uiLang: Lang, target: Lang): Set<string> {
  const q = question.toLowerCase();
  const has = (re: RegExp) => re.test(q);
  const sel = new Set<string>();
  // "I don't speak your language" fits a card in the local language, shown by a non-Slovak speaker.
  if (target === 'sk' && uiLang !== 'sk') sel.add('phNoLang');
  const wheelchair = has(/wheelchair|vozík|vozik|візк|візок|инвалид/);
  if (wheelchair) sel.add('phWheelchair');
  if (wheelchair || has(/assist|asisten|допомог|помощ/)) sel.add('phAssistance');
  if (flight?.disruption === 'cancelled' || has(/cancel|zruš|скасов|отмен/)) {
    sel.add('phCancelled');
    sel.add('phRebook');
  } else if (flight?.disruption === 'delayed' || has(/delay|mešk|затрим|задерж/)) {
    sel.add('phDelayed');
  }
  if (has(/baggage|luggage|\bbag\b|batožin|багаж/)) sel.add('phBag');
  if (regs.length) sel.add('phRights');
  sel.add('phThanks');
  return sel;
}

function phraseText(lang: Lang, key: Phrase, flightNo: string): string {
  const raw = t(lang, key);
  return flightNo ? raw.replace('{flight}', flightNo) : raw.replace(' {flight}', '').replace('{flight}', '');
}

type Props = {
  lang: Lang; // passenger's UI language
  question: string;
  response: AskResponse;
  flight?: FlightPayload;
  onClose: () => void;
};

export function StaffCard({ lang, question, response, flight, onClose }: Props) {
  const [target, setTarget] = useState<Lang>(lang === 'sk' ? 'en' : 'sk');
  const [mode, setMode] = useState<Mode>('loading');
  const [items, setItems] = useState<Item[]>([]);
  const [regs, setRegs] = useState<string[]>([]);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [showing, setShowing] = useState(false);
  const firstRef = useRef<HTMLButtonElement>(null);

  const answerRegs = useMemo(() => citedRegulations(response), [response]);
  const flightNo = useMemo(() => flightNumber(question, flight), [question, flight]);

  // Ask the backend for a card written from this conversation; fall back to the phrasebook.
  useEffect(() => {
    let current = true;
    setMode('loading');
    setShowing(false);
    staffCard({ targetLang: target, lang, question, flight })
      .then((card) => {
        if (!current) return;
        const lines = card.lines.filter((l) => !MONEY_RE.test(l.target) && !MONEY_RE.test(l.own));
        if (!lines.length) throw new Error('No usable lines');
        const next = lines.map((l, i) => ({ id: `chat-${i}`, target: l.target, own: l.own }));
        setItems(next);
        // Only regulations this answer actually cited: the backend may know more from the whole session.
        setRegs(card.regulations.filter((r) => answerRegs.includes(r)));
        setSelected(new Set(next.map((x) => x.id)));
        setMode('chat');
      })
      .catch((err) => {
        if (!current) return;
        console.warn('Staff card from chat unavailable, using standard phrases:', err);
        setItems(PHRASES.map((p) => ({ id: p, target: phraseText(target, p, flightNo), own: phraseText(lang, p, flightNo) })));
        setRegs(answerRegs);
        setSelected(suggest(question, flight, answerRegs, lang, target));
        setMode('fallback');
      });
    return () => {
      current = false;
    };
    // lang/flight/question are fixed for one opened card; refetch only when the card language changes
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [target]);

  useEffect(() => firstRef.current?.focus(), [showing]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return;
      if (showing) setShowing(false);
      else onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [showing, onClose]);

  const chosen = items.filter((x) => selected.has(x.id));
  const regLine = regs.length ? `(${t(target, 'staffRegulation')} ${regs.join(', ')})` : '';

  function toggle(id: string) {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  // Full-screen view: only the card, huge type, in the staff's language.
  if (showing) {
    return (
      <div className="staff-show" role="dialog" aria-modal="true" aria-label={t(lang, 'staffTitle')}>
        <p className="staff-show-hint">{t(lang, 'staffHint')}</p>
        <div className="staff-show-text" lang={target}>
          {chosen.map((x) => (
            <p key={x.id}>{x.target}</p>
          ))}
          {regLine && <p className="staff-show-regs">{regLine}</p>}
        </div>
        <div className="staff-show-actions">
          <button ref={firstRef} type="button" className="staff-secondary" onClick={() => setShowing(false)}>
            {t(lang, 'staffEdit')}
          </button>
          <button type="button" onClick={onClose}>
            {t(lang, 'staffClose')}
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="staff-overlay">
      <div className="staff-dialog" role="dialog" aria-modal="true" aria-labelledby="staff-title" aria-busy={mode === 'loading'}>
        <div className="staff-head">
          <h2 id="staff-title">{t(lang, 'staffTitle')}</h2>
          <button ref={firstRef} type="button" className="staff-secondary" onClick={onClose}>
            {t(lang, 'staffClose')}
          </button>
        </div>

        <div className="staff-target" role="group" aria-label={t(lang, 'staffTarget')}>
          <span>{t(lang, 'staffTarget')}:</span>
          {TARGETS.map((code) => (
            <button
              key={code}
              type="button"
              aria-pressed={target === code}
              className={target === code ? 'lang-btn is-active' : 'lang-btn'}
              onClick={() => setTarget(code)}
              disabled={mode === 'loading'}
            >
              {code.toUpperCase()}
            </button>
          ))}
        </div>

        {mode === 'loading' ? (
          <div className="thinking" role="status">
            <span className="dots" aria-hidden="true">
              <span />
              <span />
              <span />
            </span>
            <span>{t(lang, 'staffLoading')}</span>
          </div>
        ) : (
          <>
            <p className={mode === 'chat' ? 'staff-source' : 'staff-source is-fallback'} role="note">
              <span aria-hidden="true">{mode === 'chat' ? '✦ ' : 'ⓘ '}</span>
              {t(lang, mode === 'chat' ? 'staffFromChat' : 'staffFallback')}
            </p>

            <fieldset className="staff-phrases">
              <legend>{t(lang, 'staffChoose')}</legend>
              {items.map((x) => (
                <label key={x.id} className={selected.has(x.id) ? 'staff-phrase is-on' : 'staff-phrase'}>
                  <input type="checkbox" checked={selected.has(x.id)} onChange={() => toggle(x.id)} />
                  <span>
                    <span className="staff-phrase-target" lang={target}>
                      {x.target}
                    </span>
                    {target !== lang && (
                      <span className="staff-phrase-own" lang={lang}>
                        {x.own}
                      </span>
                    )}
                  </span>
                </label>
              ))}
            </fieldset>

            {regLine && (
              <p className="staff-regs" lang={target}>
                {regLine}
              </p>
            )}

            <button type="button" className="staff-show-btn" disabled={chosen.length === 0} onClick={() => setShowing(true)}>
              <span aria-hidden="true">⛶ </span>
              {t(lang, 'staffShow')}
            </button>
            {chosen.length === 0 && <p className="muted">{t(lang, 'staffEmpty')}</p>}
          </>
        )}
      </div>
    </div>
  );
}
