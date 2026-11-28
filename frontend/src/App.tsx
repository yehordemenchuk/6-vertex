import { useEffect, useRef, useState, type FormEvent } from 'react';
import { ask } from './api';
import type { AskResponse } from './types';
import { DEFAULT_LANG, t, type Lang } from './i18n';
import { AnswerBubble } from './components/AnswerBubble';

type Turn =
  | { id: number; question: string; state: 'loading' }
  | { id: number; question: string; state: 'done'; response: AskResponse }
  | { id: number; question: string; state: 'error' };

export default function App() {
  const [lang] = useState<Lang>(DEFAULT_LANG); // switcher arrives in P1
  const [turns, setTurns] = useState<Turn[]>([]);
  const [draft, setDraft] = useState('');
  const nextId = useRef(1);
  const bottomRef = useRef<HTMLDivElement>(null);
  const busy = turns.some((x) => x.state === 'loading');

  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [turns]);

  async function run(id: number, question: string) {
    try {
      const response = await ask({ question, lang });
      setTurns((ts) => ts.map((x) => (x.id === id ? { id, question, state: 'done', response } : x)));
    } catch (err) {
      // A failed fetch is NOT "I don't know" — keep it visibly distinct.
      console.error(err);
      setTurns((ts) => ts.map((x) => (x.id === id ? { id, question, state: 'error' } : x)));
    }
  }

  function submit(e: FormEvent) {
    e.preventDefault();
    const question = draft.trim();
    if (!question || busy) return;
    const id = nextId.current++;
    setTurns((ts) => [...ts, { id, question, state: 'loading' }]);
    setDraft('');
    void run(id, question);
  }

  function retry(id: number, question: string) {
    setTurns((ts) => ts.map((x) => (x.id === id ? { id, question, state: 'loading' } : x)));
    void run(id, question);
  }

  return (
    <div className="app">
      <a className="skip-link" href="#question">
        {t(lang, 'inputLabel')}
      </a>

      <header className="app-header">
        <h1>{t(lang, 'appTitle')}</h1>
        <p className="tagline">{t(lang, 'tagline')}</p>
      </header>

      <main className="chat">
        <h2 className="sr-only">{t(lang, 'conversation')}</h2>
        {turns.length === 0 && <p className="empty">{t(lang, 'empty')}</p>}

        {/* aria-live on the answer region so screen readers hear new answers */}
        <ol className="turns" aria-live="polite" aria-relevant="additions text">
          {turns.map((turn) => (
            <li key={turn.id} className="turn">
              <div className="msg msg-user">
                <span className="sr-only">{t(lang, 'you')}: </span>
                {turn.question}
              </div>

              <div className="msg msg-bot" aria-busy={turn.state === 'loading'}>
                <span className="sr-only">{t(lang, 'assistant')}: </span>
                {turn.state === 'loading' && <p className="thinking">{t(lang, 'thinking')}</p>}
                {turn.state === 'done' && <AnswerBubble response={turn.response} lang={lang} />}
                {turn.state === 'error' && (
                  <div className="net-error" role="alert">
                    <p>
                      <span aria-hidden="true">⚡ </span>
                      {t(lang, 'networkError')}
                    </p>
                    <button type="button" onClick={() => retry(turn.id, turn.question)}>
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
      </footer>
    </div>
  );
}
