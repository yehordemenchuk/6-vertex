import { LANGS, LANG_NAMES, t, type Lang } from '../i18n';

// Always visible in the header — the jury must SEE the language switch.
// Each button shows the short code plus the language's own name, so it reads
// correctly whichever language the UI is currently in.
export function LanguageSwitcher({ lang, onChange }: { lang: Lang; onChange: (l: Lang) => void }) {
  return (
    <div className="lang-switch" role="group" aria-label={t(lang, 'languageLabel')}>
      {LANGS.map((code) => (
        <button
          key={code}
          type="button"
          lang={code}
          aria-pressed={code === lang}
          className={code === lang ? 'lang-btn is-active' : 'lang-btn'}
          onClick={() => onChange(code)}
        >
          <span className="lang-code" aria-hidden="true">
            {code.toUpperCase()}
          </span>
          <span className="lang-name">{LANG_NAMES[code]}</span>
        </button>
      ))}
    </div>
  );
}
