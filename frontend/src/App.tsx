import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react';
import { AIRPORT_RE, ApiError, ask, resetSession, timeline, USE_MOCK } from './api';
import type { AskResponse, TimelineResponse } from './types';
import { DEFAULT_LANG, LANGS, t, type Lang } from './i18n';
import { EMPTY_FLIGHT, toPayload, type FlightForm, type FlightPayload } from './flight';
import { AnswerBubble } from './components/AnswerBubble';
import { LanguageSwitcher } from './components/LanguageSwitcher';
import { SuggestionChips } from './components/SuggestionChips';
import { ReceiptLegend } from './components/ReceiptLegend';
import { FlightPanel, flightSummary } from './components/FlightPanel';
import { ObservationsPanel } from './components/ObservationsPanel';
import { KioskIdleDialog } from './components/KioskIdleDialog';
import { FRAME_PARAM, MobilePreview } from './components/MobilePreview';
import { StaffCard } from './components/StaffCard';
import { ExampleCards } from './components/ExampleCards';
import { VoiceButton } from './components/VoiceButton';
import { TimelineCard } from './components/TimelineCard';
import { Thinking } from './components/Thinking';

// Each turn remembers the language it was asked in and the flight details sent
// with it: switching language later changes the UI chrome, never past answers.
type TurnBase = { id: number; question: string; lang: Lang; flight?: FlightPayload };
type Turn =
  | (TurnBase & { state: 'loading' })
  | (TurnBase & { state: 'done'; response: AskResponse })
  | (TurnBase & { state: 'error'; error: ErrorKind });

// A failure is never shown as "I don't know"; and a slow backend is not "no connection".
type ErrorKind = 'timeout' | 'server' | 'network';
function errorKind(err: unknown): ErrorKind {
  if (err instanceof ApiError) return err.status === 504 ? 'timeout' : 'server';
  return 'network';
}
const ERROR_TEXT = { timeout: 'timeoutError', server: 'serverError', network: 'networkError' } as const;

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

// Observations board: last chosen airport is remembered per browser.
type Tab = 'chat' | 'obs';
const AIRPORT_KEY = 'ask-airport-airport';
function initialAirport(): string {
  try {
    const saved = localStorage.getItem(AIRPORT_KEY);
    if (saved && AIRPORT_RE.test(saved)) return saved.toUpperCase();
  } catch {
    /* storage blocked */
  }
  return 'KSC';
}

// Kiosk mode: shared airport terminal. Start with ?kiosk (or #kiosk) or the header button.
// After KIOSK_IDLE_S without any touch/click/key/mouse movement, a dialog counts down
// KIOSK_WARN_S seconds and then clears the screen for the next passenger (privacy).
const KIOSK_IDLE_S = 120;
const KIOSK_WARN_S = 15;
function initialKiosk(): boolean {
  try {
    return new URLSearchParams(window.location.search).has('kiosk') || window.location.hash === '#kiosk';
  } catch {
    return false;
  }
}

// Phone preview: ?mobile opens it; the app inside the preview iframe runs with ?frame=mobile
// and hides the preview/kiosk controls (no nested previews).
function urlParams(): URLSearchParams {
  try {
    return new URLSearchParams(window.location.search);
  } catch {
    return new URLSearchParams();
  }
}
const IN_FRAME = urlParams().get(FRAME_PARAM) === 'mobile';
// ?dev shows the phone-preview and kiosk buttons in the header (kiosk itself starts with ?kiosk).
const DEV = urlParams().has('dev');

const baseOf = (turn: Turn): TurnBase => ({
  id: turn.id,
  question: turn.question,
  lang: turn.lang,
  flight: turn.flight,
});

const smooth = (): ScrollBehavior =>
  window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth';

export default function App() {
  const [lang, setLang] = useState<Lang>(initialLang);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [draft, setDraft] = useState('');
  const [flight, setFlight] = useState<FlightForm>(EMPTY_FLIGHT);
  const flightPayload = useMemo(() => toPayload(flight), [flight]);
  const nextId = useRef(1);
  const scrollRef = useRef<HTMLDivElement>(null);
  const questionRef = useRef<HTMLInputElement>(null);
  const turnEls = useRef(new Map<number, HTMLLIElement>());
  const busy = turns.some((x) => x.state === 'loading');
  const [tab, setTab] = useState<Tab>('chat');
  const [staffFor, setStaffFor] = useState<number | null>(null); // turn id whose staff card is open

  // Report requested from the timeline: board opens with the queue template ready.
  const [obsPrefill, setObsPrefill] = useState<{ text: string; n: number } | null>(null);

  // ---------- Personal flight timeline ----------
  type TimelineState = { number: string; data?: TimelineResponse; fetchedAt: number; loading: boolean; error?: string };
  const [tl, setTl] = useState<TimelineState | null>(null);
  const flightNo = flightPayload?.number;

  async function buildTimeline() {
    if (!flightPayload?.number) return;
    const number = flightPayload.number;
    setTl((prev) => ({ number, data: prev?.number === number ? prev.data : undefined, fetchedAt: prev?.fetchedAt ?? 0, loading: true }));
    try {
      const data = await timeline({ flight: flightPayload, lang });
      setTl({ number, data, fetchedAt: Date.now(), loading: false });
    } catch (err) {
      console.error(err);
      const message = err instanceof ApiError ? err.message : t(lang, 'tlError');
      setTl((prev) => (prev ? { ...prev, loading: false, error: message } : null));
    }
  }

  // Another flight number in "My flight" → the old timeline no longer applies.
  useEffect(() => {
    setTl((prev) => (prev && prev.number !== flightNo ? null : prev));
  }, [flightNo]);

  // Refresh every 5 minutes while it is shown (each refresh is a model call — not more often).
  const tlShown = Boolean(tl?.data) && tab === 'chat';
  useEffect(() => {
    if (!tlShown) return;
    const id = setInterval(() => void buildTimeline(), 5 * 60_000);
    return () => clearInterval(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tlShown, tl?.number]);
  const [airport, setAirport] = useState(initialAirport);

  useEffect(() => {
    try {
      localStorage.setItem(AIRPORT_KEY, airport);
    } catch {
      /* ignore */
    }
  }, [airport]);

  // A departure airport typed into "My flight" becomes the board's default airport.
  useEffect(() => {
    if (flightPayload?.from && AIRPORT_RE.test(flightPayload.from)) setAirport(flightPayload.from);
  }, [flightPayload?.from]);

  // ---------- Kiosk mode ----------
  const [kiosk, setKiosk] = useState(() => !IN_FRAME && initialKiosk());
  const [mobile, setMobile] = useState(() => !IN_FRAME && urlParams().has('mobile'));
  const [idleLeft, setIdleLeft] = useState<number | null>(null);
  const lastActive = useRef(Date.now());

  useEffect(() => {
    document.documentElement.classList.toggle('kiosk', kiosk);
  }, [kiosk]);

  function enterKiosk() {
    setKiosk(true);
    // Full screen needs a user gesture (this click); browsers may refuse — kiosk works without it.
    document.documentElement.requestFullscreen?.().catch(() => {});
  }

  function exitKiosk() {
    setKiosk(false);
    setIdleLeft(null);
    if (document.fullscreenElement) document.exitFullscreen?.().catch(() => {});
  }

  // Clear everything the previous passenger entered, including the chat session on the server side.
  function startOver() {
    setTurns([]);
    setDraft('');
    setFlight(EMPTY_FLIGHT);
    setTab('chat');
    setLang(DEFAULT_LANG);
    setIdleLeft(null);
    setStaffFor(null);
    setTl(null);
    resetSession();
    lastActive.current = Date.now();
    scrollRef.current?.scrollTo({ top: 0 });
  }

  // Latest values for the idle timer without re-arming it on every render.
  const hasContent = turns.length > 0 || draft !== '' || flightPayload !== undefined || tab !== 'chat';
  const idleState = useRef({ hasContent, busy, startOver });
  idleState.current = { hasContent, busy, startOver };

  useEffect(() => {
    if (!kiosk) return;
    const touch = () => {
      lastActive.current = Date.now();
      setIdleLeft(null);
    };
    const events = ['pointerdown', 'pointermove', 'keydown', 'wheel', 'touchstart'] as const;
    events.forEach((e) => window.addEventListener(e, touch, { capture: true, passive: true }));
    lastActive.current = Date.now();
    const timer = setInterval(() => {
      const { hasContent: dirty, busy: working, startOver: reset } = idleState.current;
      // Nothing to clear, or an answer is still coming: never count down.
      if (!dirty || working) {
        lastActive.current = Date.now();
        setIdleLeft(null);
        return;
      }
      const idle = (Date.now() - lastActive.current) / 1000;
      if (idle >= KIOSK_IDLE_S + KIOSK_WARN_S) reset();
      else if (idle >= KIOSK_IDLE_S) setIdleLeft(Math.ceil(KIOSK_IDLE_S + KIOSK_WARN_S - idle));
      else setIdleLeft(null);
    }, 1000);
    return () => {
      clearInterval(timer);
      events.forEach((e) => window.removeEventListener(e, touch, { capture: true }));
    };
  }, [kiosk]);

  // A passenger-board receipt in the chat opens the board for that airport.
  function openCommunity(code: string) {
    setAirport(code);
    setTab('obs');
  }

  useEffect(() => {
    document.documentElement.lang = lang;
    document.title = t(lang, 'appTitle');
    try {
      localStorage.setItem(LANG_KEY, lang);
    } catch {
      /* ignore */
    }
  }, [lang]);

  // New question → show it (and the loading state) at the bottom.
  useEffect(() => {
    const sc = scrollRef.current;
    if (sc) sc.scrollTo({ top: sc.scrollHeight, behavior: smooth() });
  }, [turns.length]);

  // Answer + receipts finished rendering → bring them into view. If the whole
  // turn fits, show it all; otherwise start at the answer so receipts are next.
  function reveal(id: number) {
    const li = turnEls.current.get(id);
    const sc = scrollRef.current;
    if (!li || !sc) return;
    const target = li.offsetHeight <= sc.clientHeight ? li : (li.querySelector('.msg-bot') as HTMLElement | null);
    if (!target) return;
    // Scroll only the chat pane — scrollIntoView would also move the window.
    const top = target.getBoundingClientRect().top - sc.getBoundingClientRect().top + sc.scrollTop - 12;
    sc.scrollTo({ top, behavior: smooth() });
  }

  async function run(base: TurnBase) {
    try {
      const response = await ask({ question: base.question, lang: base.lang, flight: base.flight });
      setTurns((ts) => ts.map((x) => (x.id === base.id ? { ...base, state: 'done', response } : x)));
    } catch (err) {
      // A failed fetch is NOT "I don't know" — keep it visibly distinct.
      console.error(err);
      setTurns((ts) => ts.map((x) => (x.id === base.id ? { ...base, state: 'error', error: errorKind(err) } : x)));
    }
  }

  function send(text: string, flightOverride?: FlightPayload) {
    const question = text.trim();
    if (!question || busy) return;
    const base: TurnBase = { id: nextId.current++, question, lang, flight: flightOverride ?? flightPayload };
    setTurns((ts) => [...ts, { ...base, state: 'loading' }]);
    setDraft('');
    void run(base);
  }

  // Inline answer to "what was your flight date?": store it in My flight and reply.
  function answerFlightDate(isoDate: string) {
    const next = { ...flight, date: isoDate };
    setFlight(next);
    const d = new Date(`${isoDate}T00:00:00`);
    const shown = Number.isNaN(d.getTime())
      ? isoDate
      : new Intl.DateTimeFormat(lang, { year: 'numeric', month: 'long', day: 'numeric' }).format(d);
    send(t(lang, 'followUpDateMsg').replace('{date}', shown), toPayload(next));
  }

  function submit(e: FormEvent) {
    e.preventDefault();
    send(draft);
  }

  function retry(turn: Turn) {
    const base = baseOf(turn);
    setTurns((ts) => ts.map((x) => (x.id === turn.id ? { ...base, state: 'loading' } : x)));
    void run(base);
  }

  const lastId = turns.length ? turns[turns.length - 1].id : -1;

  // Phone preview replaces the page; the chat state here is kept for when it closes.
  if (mobile) return <MobilePreview lang={lang} onExit={() => setMobile(false)} />;

  return (
    <div className="shell">
      <a className="skip-link" href="#question">
        {t(lang, 'inputLabel')}
      </a>

      {/* One compact row: name · tagline · demo flag · language switch. */}
      <header className="app-header">
        <div className="app-header-inner">
          <div className="brand">
            <h1>{t(lang, 'appTitle')}</h1>
            <p className="tagline">{t(lang, 'tagline')}</p>
            {/* Mock data is flagged here, outside the content — never inside answers or receipts. */}
            {USE_MOCK && (
              <p className="mock-badge" role="note" title={t(lang, 'mockBanner')}>
                <span aria-hidden="true">◇ </span>
                <span className="sr-only">{t(lang, 'mockBanner')}</span>
                <span aria-hidden="true">{t(lang, 'mockBadge')}</span>
              </p>
            )}
          </div>
          <div className="header-actions">
            {kiosk ? (
              <>
                <button type="button" className="hdr-btn hdr-btn-primary" onClick={startOver}>
                  <span aria-hidden="true">↺ </span>
                  {t(lang, 'kioskStartOver')}
                </button>
                <button type="button" className="hdr-btn" onClick={exitKiosk}>
                  {t(lang, 'kioskExit')}
                </button>
              </>
            ) : IN_FRAME || !DEV ? null : (
              <>
                <button type="button" className="hdr-btn" onClick={() => setMobile(true)} title={t(lang, 'mobileOnHint')}>
                  <span aria-hidden="true">📱 </span>
                  {t(lang, 'mobileOn')}
                </button>
                <button type="button" className="hdr-btn" onClick={enterKiosk} title={t(lang, 'kioskOnHint')}>
                  <span aria-hidden="true">⛶ </span>
                  {t(lang, 'kioskOn')}
                </button>
              </>
            )}
            <LanguageSwitcher lang={lang} onChange={setLang} />
          </div>
        </div>
      </header>

      <nav className="tabs" aria-label={t(lang, 'tabsLabel')}>
        <div className="tabs-inner" role="tablist">
          {(['chat', 'obs'] as const).map((id) => (
            <button
              key={id}
              type="button"
              role="tab"
              id={`tab-${id}`}
              aria-selected={tab === id}
              aria-controls={`panel-${id}`}
              className={tab === id ? 'tab is-active' : 'tab'}
              onClick={() => setTab(id)}
            >
              {t(lang, id === 'chat' ? 'tabChat' : 'tabObservations')}
            </button>
          ))}
        </div>
      </nav>

      <div className="chat-scroll" id="panel-obs" role="tabpanel" aria-labelledby="tab-obs" hidden={tab !== 'obs'}>
        <div className="chat">
          <ObservationsPanel
            lang={lang}
            airport={airport}
            onAirportChange={setAirport}
            active={tab === 'obs'}
            prefill={obsPrefill}
          />
        </div>
      </div>

      <div className="chat-scroll" ref={scrollRef} id="panel-chat" role="tabpanel" aria-labelledby="tab-chat" hidden={tab !== 'chat'}>
        <main className="chat">
          <h2 className="sr-only">{t(lang, 'conversation')}</h2>

          {/* Personal timeline for the flight in "My flight" — every row with its receipt. */}
          {tl?.data ? (
            <TimelineCard
              lang={lang}
              data={tl.data}
              fetchedAt={tl.fetchedAt}
              loading={tl.loading}
              onRefresh={() => void buildTimeline()}
              onHide={() => setTl(null)}
              onOpenCommunity={openCommunity}
              onReportQueue={(code) => {
                setObsPrefill({ text: t(lang, 'obsTplQueue'), n: Date.now() });
                openCommunity(code);
              }}
              onAsk={(question) => send(question)}
            />
          ) : (
            flightNo && (
              <div className="tl-start">
                {tl?.loading ? (
                  <div className="thinking" role="status">
                    <span className="dots" aria-hidden="true">
                      <span />
                      <span />
                      <span />
                    </span>
                    <span>{t(lang, 'tlLoading')}</span>
                  </div>
                ) : (
                  <button type="button" className="tl-build" onClick={() => void buildTimeline()}>
                    <span aria-hidden="true">⏱ </span>
                    {t(lang, 'tlBuild').replace('{flight}', flightNo)}
                  </button>
                )}
                {tl?.error && !tl.loading && (
                  <p className="obs-error" role="alert">
                    <span aria-hidden="true">⚡ </span>
                    {t(lang, 'tlError')} {tl.error !== t(lang, 'tlError') ? tl.error : ''}
                  </p>
                )}
              </div>
            )
          )}
          {turns.length === 0 && (
            <div className="intro">
              {/* The pitch in five seconds: the promise, then what it means. */}
              <div className="hero">
                <h2 className="hero-title">{t(lang, 'tagline')}</h2>
                <p className="hero-sub">{t(lang, 'empty')}</p>
              </div>
              <ExampleCards lang={lang} disabled={busy} onPick={(q) => send(q)} />
              <ReceiptLegend lang={lang} />
            </div>
          )}

          {/* aria-live on the answer region so screen readers hear new answers */}
          <ol className="turns" aria-live="polite" aria-relevant="additions text">
            {turns.map((turn) => (
              <li
                key={turn.id}
                className="turn"
                ref={(el) => {
                  if (el) turnEls.current.set(turn.id, el);
                  else turnEls.current.delete(turn.id);
                }}
              >
                <div className="msg msg-user">
                  <span className="sr-only">{t(lang, 'you')}: </span>
                  <span lang={turn.lang}>{turn.question}</span>
                  {turn.flight && (
                    <span className="msg-flight">
                      <span aria-hidden="true">✈ </span>
                      <span className="sr-only">{t(lang, 'flightWith')}: </span>
                      {flightSummary(turn.flight, lang)}
                    </span>
                  )}
                </div>

                <div className="msg msg-bot" aria-busy={turn.state === 'loading'}>
                  <span className="sr-only">{t(lang, 'assistant')}: </span>
                  {turn.state === 'loading' && <Thinking lang={lang} />}
                  {turn.state === 'done' && (
                    <AnswerBubble
                      response={turn.response}
                      lang={lang}
                      askedLang={turn.lang}
                      onComplete={() => reveal(turn.id)}
                      onFlightDate={turn.id === lastId && !busy ? answerFlightDate : undefined}
                      onOpenCommunity={openCommunity}
                      onShowStaff={() => setStaffFor(turn.id)}
                    />
                  )}
                  {turn.state === 'error' && (
                    <div className="net-error" role="alert">
                      <p>
                        <span aria-hidden="true">⚡ </span>
                        {t(lang, ERROR_TEXT[turn.error])}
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
        </main>
      </div>

      <footer className="composer" hidden={tab !== 'chat'}>
        <div className="composer-inner">
          {/* On the empty screen the same questions are the example cards — no duplicate row. */}
          {turns.length > 0 && <SuggestionChips lang={lang} disabled={busy} onPick={(q) => send(q)} />}
          {/* Flight panel sits beside (not inside) the form, so Enter in its fields never sends a question. */}
          <div className="composer-row">
          <FlightPanel lang={lang} value={flight} payload={flightPayload} onChange={setFlight} />
          <form onSubmit={submit} className="composer-form">
            <label htmlFor="question" className="sr-only">
              {t(lang, 'inputLabel')}
            </label>
            <input
              id="question"
              ref={questionRef}
              type="text"
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              placeholder={t(lang, 'inputPlaceholder')}
              autoComplete="off"
              maxLength={1000}
            />
            {/* Speech → text in the field; the passenger checks it and presses Ask. */}
            <VoiceButton
              lang={lang}
              disabled={busy}
              draft={draft}
              onText={setDraft}
              onDone={() => questionRef.current?.focus()}
            />
            <button type="submit" disabled={busy || !draft.trim()}>
              {t(lang, 'send')}
            </button>
          </form>
          </div>
        </div>
      </footer>
      {(() => {
        const turn = turns.find((x) => x.id === staffFor);
        return turn && turn.state === 'done' ? (
          <StaffCard
            lang={lang}
            question={turn.question}
            response={turn.response}
            flight={turn.flight}
            onClose={() => setStaffFor(null)}
          />
        ) : null;
      })()}

      {kiosk && idleLeft !== null && (
        <KioskIdleDialog
          lang={lang}
          secondsLeft={idleLeft}
          onContinue={() => {
            lastActive.current = Date.now();
            setIdleLeft(null);
          }}
        />
      )}
    </div>
  );
}
