import { LANGS, LANG_NAMES, t, type Lang } from '../i18n';

// Always visible in the header — the jury must SEE the language switch.
// Compact: the short code is shown; the language's own name is the accessible
// name and the tooltip, so it reads correctly whatever the current UI language.
export function LanguageSwitcher({ lang, onChange }: { lang: Lang; onChange: (l: Lang) => void }) {
  return (
    <div className="lang-switch" role="group" aria-label={t(lang, 'languageLabel')}>
      {LANGS.map((code) => (
        <button
          key={code}
          type="button"
          lang={code}
          title={LANG_NAMES[code]}
          aria-pressed={code === lang}
          className={code === lang ? 'lang-btn is-active' : 'lang-btn'}
          onClick={() => onChange(code)}
        >
          <span aria-hidden="true">{code.toUpperCase()}</span>
          <span className="sr-only">{LANG_NAMES[code]}</span>
        </button>
      ))}
    </div>
  );
}
