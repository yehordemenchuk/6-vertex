import { useEffect, useRef, useState } from 'react';
import { t, type Lang, type StringKey } from '../i18n';

// Voice input via the browser's speech recognition (Web Speech API).
// Speech becomes text in the question field as the passenger talks; the question
// is NOT sent automatically — the passenger checks the text and presses "Ask".
// Chrome/Edge (incl. Android) support it; elsewhere the button is not shown.
// Note: in Chrome the audio is recognised by Google's servers (needs internet).

type Recognition = {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  maxAlternatives: number;
  start: () => void;
  stop: () => void;
  abort: () => void;
  onresult: ((e: { resultIndex: number; results: ArrayLike<ArrayLike<{ transcript: string }> & { isFinal: boolean }> }) => void) | null;
  onerror: ((e: { error: string }) => void) | null;
  onend: (() => void) | null;
};
type RecognitionCtor = new () => Recognition;

function recognitionCtor(): RecognitionCtor | null {
  if (typeof window === 'undefined') return null;
  const w = window as unknown as { SpeechRecognition?: RecognitionCtor; webkitSpeechRecognition?: RecognitionCtor };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

const SPEECH_LANG: Record<Lang, string> = { en: 'en-US', sk: 'sk-SK', uk: 'uk-UA' };

const ERRORS: Record<string, StringKey> = {
  'not-allowed': 'voiceDenied',
  'service-not-allowed': 'voiceDenied',
  'audio-capture': 'voiceDenied',
  'no-speech': 'voiceNoSpeech',
  network: 'voiceNetwork',
};

type Props = {
  lang: Lang;
  disabled: boolean;
  draft: string; // current question text; speech is appended to it
  onText: (text: string) => void;
  onDone?: () => void; // e.g. focus the field so the passenger can edit / press Enter
};

export function VoiceButton({ lang, disabled, draft, onText, onDone }: Props) {
  const Ctor = useRef(recognitionCtor()).current;
  const rec = useRef<Recognition | null>(null);
  const prefix = useRef('');
  const [listening, setListening] = useState(false);
  const [error, setError] = useState<StringKey | null>(null);

  // Stop listening when the component goes away (tab switch, kiosk reset, …).
  useEffect(() => () => rec.current?.abort(), []);

  // Errors are shown briefly, then cleared (they cover the chip row while visible).
  useEffect(() => {
    if (!error) return;
    const id = setTimeout(() => setError(null), 6000);
    return () => clearTimeout(id);
  }, [error]);

  if (!Ctor) return null;

  function start() {
    if (!Ctor) return;
    setError(null);
    const r = new Ctor();
    r.lang = SPEECH_LANG[lang];
    r.interimResults = true; // text appears while speaking
    r.continuous = false; // stops by itself after a pause
    r.maxAlternatives = 1;
    prefix.current = draft.trim() ? `${draft.trim()} ` : '';

    r.onresult = (e) => {
      let text = '';
      for (let i = 0; i < e.results.length; i++) text += e.results[i][0].transcript;
      onText(prefix.current + text.trimStart());
    };
    r.onerror = (e) => {
      if (e.error !== 'aborted') setError(ERRORS[e.error] ?? 'voiceError');
    };
    r.onend = () => {
      setListening(false);
      rec.current = null;
      onDone?.();
    };

    rec.current = r;
    try {
      r.start();
      setListening(true);
    } catch {
      setError('voiceError');
      rec.current = null;
    }
  }

  function stop() {
    rec.current?.stop();
  }

  return (
    <>
      <button
        type="button"
        className={listening ? 'voice-btn is-listening' : 'voice-btn'}
        onClick={listening ? stop : start}
        disabled={disabled && !listening}
        aria-pressed={listening}
        aria-label={t(lang, listening ? 'voiceStop' : 'voiceStart')}
        title={t(lang, listening ? 'voiceStop' : 'voiceStart')}
      >
        <span aria-hidden="true">{listening ? '■' : '🎤'}</span>
      </button>
      {/* Status for everyone: visible text + announced to screen readers. */}
      <span
        className={error && !listening ? 'voice-status is-error' : 'voice-status'}
        role="status"
        aria-live="polite"
      >
        {listening ? t(lang, 'voiceListening') : error ? t(lang, error) : ''}
      </span>
    </>
  );
}
