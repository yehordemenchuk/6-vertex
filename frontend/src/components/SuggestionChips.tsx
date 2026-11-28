import { t, type Lang, type StringKey } from '../i18n';

// The five demo beats, in pitch order. One click = one beat; no typing on stage.
// Only the QUESTIONS live here (via i18n) — never answer content.
const CHIPS: { label: StringKey; question: StringKey }[] = [
  { label: 'chipPharmacyLabel', question: 'chipPharmacy' },
  { label: 'chipRightsLabel', question: 'chipRights' },
  { label: 'chipNightLabel', question: 'chipNight' },
  { label: 'chipGuardLabel', question: 'chipGuard' },
  { label: 'chipLuggageLabel', question: 'chipLuggage' },
];

type Props = { lang: Lang; disabled: boolean; onPick: (question: string) => void };

export function SuggestionChips({ lang, disabled, onPick }: Props) {
  return (
    <div className="chips" role="group" aria-label={t(lang, 'suggestionsLabel')}>
      {CHIPS.map((c) => (
        <button
          key={c.question}
          type="button"
          className="chip"
          disabled={disabled}
          title={t(lang, c.question)}
          onClick={() => onPick(t(lang, c.question))}
        >
          {t(lang, c.label)}
        </button>
      ))}
    </div>
  );
}
