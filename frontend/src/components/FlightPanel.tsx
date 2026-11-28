import type { ChangeEvent } from 'react';
import { t, type Lang } from '../i18n';
import { EMPTY_FLIGHT, type Disruption, type FlightForm, type FlightPayload } from '../flight';

// One-line, localised summary of what is being sent: "OK123 · 28 Nov 2026 · KSC → VIE · Delayed 3.5 h".
export function flightSummary(p: FlightPayload, lang: Lang): string {
  const parts: string[] = [];
  if (p.number) parts.push(p.number);
  if (p.date) {
    const d = new Date(`${p.date}T00:00:00`);
    parts.push(
      Number.isNaN(d.getTime())
        ? p.date
        : new Intl.DateTimeFormat(lang, { year: 'numeric', month: 'short', day: 'numeric' }).format(d),
    );
  }
  if (p.from || p.to) parts.push(`${p.from ?? '?'} → ${p.to ?? '?'}`);
  if (p.disruption === 'cancelled') parts.push(t(lang, 'disruptionCancelled'));
  if (p.disruption === 'delayed') {
    const hours =
      p.arrival_delay_hours !== undefined
        ? ' ' + new Intl.NumberFormat(lang, { style: 'unit', unit: 'hour', unitDisplay: 'short' }).format(p.arrival_delay_hours)
        : '';
    parts.push(t(lang, 'disruptionDelayed') + hours);
  }
  return parts.join(' · ');
}

type Props = {
  lang: Lang;
  value: FlightForm;
  payload: FlightPayload | undefined;
  onChange: (f: FlightForm) => void;
};

export function FlightPanel({ lang, value, payload, onChange }: Props) {
  const set =
    (key: keyof FlightForm) =>
    (e: ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
      onChange({ ...value, [key]: e.target.value });

  return (
    // Collapsed: a chip in the same row as the demo questions.
    // Open: the fields float above the composer instead of pushing the layout.
    <details
      className={payload ? 'flight has-flight' : 'flight'}
      onKeyDown={(e) => {
        if (e.key === 'Escape') {
          const d = e.currentTarget;
          d.open = false;
          d.querySelector('summary')?.focus();
        }
      }}
    >
      <summary>
        <span aria-hidden="true">✈ </span>
        <span className="flight-title">{t(lang, 'flightToggle')}</span>
        {payload && (
          <span className="flight-summary">
            <span className="sr-only">: </span>
            {flightSummary(payload, lang)}
          </span>
        )}
      </summary>

      <fieldset className="flight-fields">
        <legend className="sr-only">{t(lang, 'flightToggle')}</legend>
        <p className="flight-hint">
          {payload ? `${flightSummary(payload, lang)} — ${t(lang, 'flightAttached')}` : t(lang, 'flightOptional')}
        </p>
        <label>
          <span>{t(lang, 'flightNumber')}</span>
          <input
            id="flight-number"
            value={value.number}
            onChange={set('number')}
            placeholder={t(lang, 'flightNumberHint')}
            autoComplete="off"
            maxLength={10}
          />
        </label>
        <label>
          <span>{t(lang, 'flightDate')}</span>
          <input id="flight-date" type="date" value={value.date} onChange={set('date')} />
        </label>
        <label>
          <span>{t(lang, 'flightFrom')}</span>
          <input
            id="flight-from"
            value={value.from}
            onChange={set('from')}
            placeholder={t(lang, 'flightCodeHint')}
            autoComplete="off"
            maxLength={40}
          />
        </label>
        <label>
          <span>{t(lang, 'flightTo')}</span>
          <input
            id="flight-to"
            value={value.to}
            onChange={set('to')}
            placeholder={t(lang, 'flightCodeHint')}
            autoComplete="off"
            maxLength={40}
          />
        </label>
        <label>
          <span>{t(lang, 'flightDisruption')}</span>
          <select id="flight-disruption" value={value.disruption} onChange={set('disruption')}>
            <option value={'' satisfies Disruption}>{t(lang, 'disruptionNone')}</option>
            <option value={'delayed' satisfies Disruption}>{t(lang, 'disruptionDelayed')}</option>
            <option value={'cancelled' satisfies Disruption}>{t(lang, 'disruptionCancelled')}</option>
          </select>
        </label>
        {value.disruption === 'delayed' && (
          <label>
            <span>{t(lang, 'flightDelayHours')}</span>
            <input
              id="flight-delay"
              type="number"
              inputMode="decimal"
              min={0}
              max={72}
              step={0.5}
              value={value.arrival_delay_hours}
              onChange={set('arrival_delay_hours')}
            />
          </label>
        )}
        {payload && (
          <button type="button" className="flight-clear" onClick={() => onChange(EMPTY_FLIGHT)}>
            {t(lang, 'flightClear')}
          </button>
        )}
      </fieldset>
    </details>
  );
}
