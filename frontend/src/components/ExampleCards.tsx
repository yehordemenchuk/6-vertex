import { t, type Lang } from '../i18n';
import { DEMO_QUESTIONS } from './SuggestionChips';

// Empty state: the five demo questions as cards. Tap = ask. Shows at a glance what the
// assistant can do — a sourced answer, rights by date, a source conflict, a refusal and
// an honest "I don't know". After the first question the same set lives in the chip row.
export function ExampleCards({ lang, disabled, onPick }: { lang: Lang; disabled: boolean; onPick: (q: string) => void }) {
  return (
    <section className="examples" aria-labelledby="examples-title">
      <h2 id="examples-title" className="section-label">
        {t(lang, 'examplesTitle')}
      </h2>
      <div className="examples-grid">
        {DEMO_QUESTIONS.map((ex) => (
          // Short label on screen so all five fit one phone screen; the full question is sent
          // (and shown as the tooltip).
          <button
            key={ex.question}
            type="button"
            className="example"
            disabled={disabled}
            title={t(lang, ex.question)}
            onClick={() => onPick(t(lang, ex.question))}
          >
            <span className="example-icon" aria-hidden="true">
              {ex.icon}
            </span>
            <span className="example-q">{t(lang, ex.label)}</span>
            <span className="example-hint">{t(lang, ex.hint)}</span>
          </button>
        ))}
      </div>
    </section>
  );
}
