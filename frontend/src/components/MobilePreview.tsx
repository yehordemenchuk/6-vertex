import { useEffect, useRef } from 'react';
import { t, type Lang } from '../i18n';

// Phone-sized preview of the app. It is a real second instance in an <iframe>,
// so the CSS media queries see a 390 px wide viewport — exactly as on a phone.
export const PHONE = { w: 390, h: 844 };
export const FRAME_PARAM = 'frame';

export function MobilePreview({ lang, onExit }: { lang: Lang; onExit: () => void }) {
  const exitBtn = useRef<HTMLButtonElement>(null);
  useEffect(() => exitBtn.current?.focus(), []);

  const src = `${window.location.pathname}?${FRAME_PARAM}=mobile`;

  return (
    <div className="mobile-stage">
      <div className="mobile-bar">
        <span className="mobile-label">
          <span aria-hidden="true">📱 </span>
          {t(lang, 'mobileLabel').replace('{w}', String(PHONE.w)).replace('{h}', String(PHONE.h))}
        </span>
        <button ref={exitBtn} type="button" className="hdr-btn" onClick={onExit}>
          {t(lang, 'mobileExit')}
        </button>
      </div>
      <div className="mobile-phone">
        <iframe src={src} title={t(lang, 'mobileFrameTitle')} width={PHONE.w} height={PHONE.h} allow="microphone" />
      </div>
    </div>
  );
}
