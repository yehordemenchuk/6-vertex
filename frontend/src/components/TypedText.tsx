import { useEffect, useState } from 'react';

// Reveals already-received text progressively (the backend does not stream).
// The text itself is never altered. Finishes in ~1s regardless of length;
// skipped entirely for prefers-reduced-motion. Screen readers get the full
// text at once instead of character-by-character updates.
const TOTAL_MS = 1000;
const TICK_MS = 16;

function prefersReducedMotion() {
  return typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
}

export function TypedText({ text, onDone }: { text: string; onDone: () => void }) {
  const [shown, setShown] = useState(() => (prefersReducedMotion() ? text.length : 0));
  const done = shown >= text.length;

  useEffect(() => {
    if (done) {
      onDone();
      return;
    }
    const step = Math.max(1, Math.ceil(text.length / (TOTAL_MS / TICK_MS)));
    const id = setTimeout(() => setShown((n) => Math.min(text.length, n + step)), TICK_MS);
    return () => clearTimeout(id);
  }, [shown, done, text.length, onDone]);

  return (
    <>
      <span aria-hidden={!done}>
        {text.slice(0, shown)}
        {!done && <span className="caret" aria-hidden="true" />}
      </span>
      {!done && <span className="sr-only">{text}</span>}
    </>
  );
}
