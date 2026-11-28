import { useEffect, useState } from 'react';
import { t, type Lang } from '../i18n';

// Loading state for an answer. Answers can take up to ~30 s (the agent searches
// documents and the web), so after a few seconds we say so — instead of dots
// that look frozen.
const SLOW_AFTER_MS = 8_000;

export function Thinking({ lang }: { lang: Lang }) {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const id = setTimeout(() => setSlow(true), SLOW_AFTER_MS);
    return () => clearTimeout(id);
  }, []);

  return (
    <div className="thinking">
      <span className="dots" aria-hidden="true">
        <span />
        <span />
        <span />
      </span>
      <span>
        {t(lang, 'thinking')}
        {slow && <span className="thinking-slow"> {t(lang, 'thinkingSlow')}</span>}
      </span>
    </div>
  );
}
