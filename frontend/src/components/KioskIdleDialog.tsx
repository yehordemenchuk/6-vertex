import { useEffect, useRef } from 'react';
import { t, type Lang } from '../i18n';

// Shown on a shared kiosk before the screen is cleared for the next passenger.
// Any touch, click or key press (anywhere) counts as "still here".
export function KioskIdleDialog({ lang, secondsLeft, onContinue }: { lang: Lang; secondsLeft: number; onContinue: () => void }) {
  const btn = useRef<HTMLButtonElement>(null);
  useEffect(() => btn.current?.focus(), []);

  return (
    <div className="kiosk-overlay">
      <div className="kiosk-dialog" role="alertdialog" aria-modal="true" aria-labelledby="kiosk-idle-title" aria-describedby="kiosk-idle-body">
        <h2 id="kiosk-idle-title">{t(lang, 'kioskIdleTitle')}</h2>
        <p id="kiosk-idle-body" aria-live="polite">
          {t(lang, 'kioskIdleBody').replace('{s}', String(secondsLeft))}
        </p>
        <button ref={btn} type="button" onClick={onContinue}>
          {t(lang, 'kioskContinue')}
        </button>
      </div>
    </div>
  );
}
