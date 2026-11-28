import { useEffect, useMemo, useRef, useState } from 'react';
import type { AskResponse } from '../types';
import type { FlightPayload } from '../flight';
import { t, type Lang, type StringKey } from '../i18n';
import { isLegal } from './SourceCard';

// "Show this to staff": a large card the passenger turns towards airport staff.
// Built ONLY from fixed, pre-translated phrases in i18n.ts (never a machine
// translation of the answer). The passenger sees every phrase in their own
// language too, so they know exactly what the card says.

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

// Flight number: from "My flight", else as typed in the question ("FR4766", "W6 6158").
function flightNumber(question: string, flight?: FlightPayload): string {
  if (flight?.number) return flight.number;
  const m = question.toUpperCase().match(/\b([A-Z]{2}|[A-Z]\d|\d[A-Z])\s?(\d{1,4})\b/);
  return m ? `${m[1]} ${m[2]}` : ''; // airline code + number, as on boarding passes: "W6 6158"
}

// Regulation numbers cited by the answer's legal receipts, e.g. "261/2004".
function citedRegulations(response: AskResponse): string[] {
  const nums = new Set<string>();
  for (const s of response.sources ?? []) {
    if (!isLegal(s)) continue;
    const m = `${s.title} ${s.url}`.match(/\b(\d{3,4})\/(\d{4})\b|\/(\d{4})\/(\d{3,4})\//);
    if (m) nums.add(m[1] ? `${m[1]}/${m[2]}` : `${m[4]}/${m[3]}`);
  }
  return [...nums];
}

// Pre-select phrases from what the passenger already told us; they can change any.
function suggest(question: string, flight: FlightPayload | undefined, regs: string[], uiLang: Lang, target: Lang): Set<Phrase> {
  const q = question.toLowerCase();
  const has = (re: RegExp) => re.test(q);
  const sel = new Set<Phrase>();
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
  const regs = useMemo(() => citedRegulations(response), [response]);
  const flightNo = useMemo(() => flightNumber(question, flight), [question, flight]);
  const [selected, setSelected] = useState(() => suggest(question, flight, regs, lang, target));
  const [showing, setShowing] = useState(false);
  const firstRef = useRef<HTMLButtonElement>(null);

  useEffect(() => firstRef.current?.focus(), [showing]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') (showing ? setShowing(false) : onClose());
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [showing, onClose]);

  const chosen = PHRASES.filter((p) => selected.has(p));
  const regLine = regs.length ? `(${t(target, 'staffRegulation')} ${regs.join(', ')})` : '';

  function toggle(p: Phrase) {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(p)) next.delete(p);
      else next.add(p);
      return next;
    });
  }

  // Full-screen view: only the card, huge type, in the staff's language.
  if (showing) {
    return (
      <div className="staff-show" role="dialog" aria-modal="true" aria-label={t(lang, 'staffTitle')}>
        <p className="staff-show-hint">{t(lang, 'staffHint')}</p>
        <div className="staff-show-text" lang={target}>
          {chosen.map((p) => (
            <p key={p}>{phraseText(target, p, flightNo)}</p>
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
      <div className="staff-dialog" role="dialog" aria-modal="true" aria-labelledby="staff-title">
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
            >
              {code.toUpperCase()}
            </button>
          ))}
        </div>

        <fieldset className="staff-phrases">
          <legend>{t(lang, 'staffChoose')}</legend>
          {PHRASES.map((p) => (
            <label key={p} className={selected.has(p) ? 'staff-phrase is-on' : 'staff-phrase'}>
              <input type="checkbox" checked={selected.has(p)} onChange={() => toggle(p)} />
              <span>
                <span className="staff-phrase-target" lang={target}>
                  {phraseText(target, p, flightNo)}
                </span>
                {target !== lang && (
                  <span className="staff-phrase-own" lang={lang}>
                    {phraseText(lang, p, flightNo)}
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
      </div>
    </div>
  );
}
