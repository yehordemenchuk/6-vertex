import { useEffect, useRef, useState, type FormEvent } from 'react';
import { ask } from './api';
import type { AskResponse } from './types';
import { DEFAULT_LANG, LANGS, t, type Lang } from './i18n';
import { AnswerBubble } from './components/AnswerBubble';
import { LanguageSwitcher } from './components/LanguageSwitcher';
import { SuggestionChips } from './components/SuggestionChips';

// Each turn remembers the language it was asked in: switching language later
// changes the UI chrome, never the answers already given.
type TurnBase = { id: number; question: string; lang: Lang };
type Turn =
  | (TurnBase & { state: 'loading' })
  | (TurnBase & { state: 'done'; response: AskResponse })
  | (TurnBase & { state: 'error' });

const LANG_KEY = 'ask-airport-lang';
function initialLang(): Lang {
  try {
    const saved = localStorage.getItem(LANG_KEY);
    if (saved && (LANGS as readonly string[]).includes(saved)) return saved as Lang;
  } catch {
    /* storage blocked — fall through */
  }
  return DEFAULT_LANG;
}

export default function App() {
  const [lang, setLang] = useState<Lang>(initialLang);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [draft, setDraft] = useState('');
  const nextId = useRef(1);
  const bottomRef = useRef<HTMLDivElement>(null);
  const busy = turns.some((x) => x.state === 'loading');

  useEffect(() => {
    document.documentElement.lang = lang;
    document.title = t(lang, 'appTitle');
    try {
      localStorage.setItem(LANG_KEY, lang);
    } catch {
      /* ignore */
    }
  }, [lang]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [turns]);

  async function run(base: TurnBase) {
    try {
      const response = await ask({ question: base.question, lang: base.lang });
      setTurns((ts) => ts.map((x) => (x.id === base.id ? { ...base, state: 'done', response } : x)));
    } catch (err) {
      // A failed fetch is NOT "I don't know" — keep it visibly distinct.
      console.error(err);
      setTurns((ts) => ts.map((x) => (x.id === base.id ? { ...base, state: 'error' } : x)));
    }
  }

  function send(text: string) {
    const question = text.trim();
    if (!question || busy) return;
    const base: TurnBase = { id: nextId.current++, question, lang };
    setTurns((ts) => [...ts, { ...base, state: 'loading' }]);
    setDraft('');
    void run(base);
  }

  function submit(e: FormEvent) {
    e.preventDefault();
    send(draft);
  }

  function retry(turn: Turn) {
    const base: TurnBase = { id: turn.id, question: turn.question, lang: turn.lang };
    setTurns((ts) => ts.map((x) => (x.id === turn.id ? { ...base, state: 'loading' } : x)));
    void run(base);
  }

  return (
    <>
      <a className="skip-link" href="#question">
        {t(lang, 'inputLabel')}
      </a>

      <header className="app-header">
        <div className="app-header-inner">
          <div className="brand">
            <h1>{t(lang, 'appTitle')}</h1>
            <p className="tagline">{t(lang, 'tagline')}</p>
          </div>
          <LanguageSwitcher lang={lang} onChange={setLang} />
        </div>
      </header>

    <div className="app">
      <main className="chat">
        <h2 className="sr-only">{t(lang, 'conversation')}</h2>
        {turns.length === 0 && <p className="empty">{t(lang, 'empty')}</p>}

        {/* aria-live on the answer region so screen readers hear new answers */}
        <ol className="turns" aria-live="polite" aria-relevant="additions text">
          {turns.map((turn) => (
            <li key={turn.id} className="turn">
              <div className="msg msg-user">
                <span className="sr-only">{t(lang, 'you')}: </span>
                <span lang={turn.lang}>{turn.question}</span>
              </div>

              <div className="msg msg-bot" aria-busy={turn.state === 'loading'}>
                <span className="sr-only">{t(lang, 'assistant')}: </span>
                {turn.state === 'loading' && (
                  <div className="thinking">
                    <span className="dots" aria-hidden="true">
                      <span />
                      <span />
                      <span />
                    </span>
                    <span>{t(lang, 'thinking')}</span>
                  </div>
                )}
                {turn.state === 'done' && <AnswerBubble response={turn.response} lang={lang} askedLang={turn.lang} />}
                {turn.state === 'error' && (
                  <div className="net-error" role="alert">
                    <p>
                      <span aria-hidden="true">⚡ </span>
                      {t(lang, 'networkError')}
                    </p>
                    <button type="button" onClick={() => retry(turn)}>
                      {t(lang, 'retry')}
                    </button>
                  </div>
                )}
              </div>
            </li>
          ))}
        </ol>
        <div ref={bottomRef} />
      </main>

      <footer className="composer">
        <div className="composer-inner">
        <SuggestionChips lang={lang} disabled={busy} onPick={send} />
        <form onSubmit={submit} className="composer-form">
          <label htmlFor="question" className="sr-only">
            {t(lang, 'inputLabel')}
          </label>
          <input
            id="question"
            type="text"
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            placeholder={t(lang, 'inputPlaceholder')}
            autoComplete="off"
            maxLength={1000}
          />
          <button type="submit" disabled={busy || !draft.trim()}>
            {t(lang, 'send')}
          </button>
        </form>
        </div>
      </footer>
    </div>
    </>
  );
}
