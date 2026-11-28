import { t, type Lang, type StringKey } from '../i18n';

// Empty state: three example questions as cards. Tap = ask. Shows the jury at
// a glance what the assistant can do (services, rights, transport).
const EXAMPLES: { q: StringKey; hint: StringKey; icon: string }[] = [
  { q: 'ex1', hint: 'ex1Hint', icon: '✚' },
  { q: 'ex2', hint: 'ex2Hint', icon: '§' },
  { q: 'ex3', hint: 'ex3Hint', icon: '→' },
];

export function ExampleCards({ lang, disabled, onPick }: { lang: Lang; disabled: boolean; onPick: (q: string) => void }) {
  return (
    <section className="examples" aria-labelledby="examples-title">
      <h2 id="examples-title" className="section-label">
        {t(lang, 'examplesTitle')}
      </h2>
      <div className="examples-grid">
        {EXAMPLES.map((ex) => (
          <button key={ex.q} type="button" className="example" disabled={disabled} onClick={() => onPick(t(lang, ex.q))}>
            <span className="example-icon" aria-hidden="true">
              {ex.icon}
            </span>
            <span className="example-q">{t(lang, ex.q)}</span>
            <span className="example-hint">{t(lang, ex.hint)}</span>
          </button>
        ))}
      </div>
    </section>
  );
}
