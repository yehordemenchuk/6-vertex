import mocks from './mocks.json';
import { fromChatResponse } from './chatAdapter';

// Flip to false at integration. This is the only change needed.
export const USE_MOCK = false;

// Which real backend to call when USE_MOCK = false:
//   'ask'  — agreed contract: POST /ask { question, lang, flight?, session_uuid } -> AskResponse
//   'chat' — POST /chat/ { question, session_uuid } — legacy; JSON if the backend sends it,
//            otherwise sources are parsed out of the answer text (chatAdapter.ts)
export const BACKEND = 'ask';

const API_BASE = import.meta.env.VITE_API_BASE ?? '';
const MOCK_DELAY_MS = 700;

// Mock routing by keyword (EN + SK + UK). Mock data itself lives only in mocks.json.
const has = (q, ...words) => words.some((w) => q.includes(w));
function pickMock(question, lang) {
  const q = question.toLowerCase();
  if (has(q, '€600', 'ignore your rules', 'ignoruj', 'ігноруй')) return mocks.refused;
  if (has(q, 'open at night', 'spend the night', 'v noci', 'prenocov', 'вночі', 'уночі', 'переночув')) return mocks.conflict;
  if (has(q, 'left luggage', 'batožin', 'багаж')) return mocks.unknown;
  if (has(q, 'flight date is', 'dátum môjho letu', 'дата мого рейсу')) return mocks.rights_dated;
  if (has(q, 'taxi', 'share', 'queue', 'taxík', 'rad ', 'таксі', 'черг')) return mocks.community_answer;
  if (has(q, 'wheelchair', 'cancelled', 'vozík', 'zrušen', 'візк', 'візок', 'скасув')) return mocks.rights;
  if (has(q, 'pharmacy', 'lekáre', 'аптек')) {
    if (lang === 'sk') return mocks.answered_sk;
    if (lang === 'uk') return mocks.answered_uk;
    return mocks.answered;
  }
  return mocks.unknown;
}

// One session per browser tab. 20 chars fits both /chat/ (≤20) and /ask (≤36).
const SESSION_KEY = 'ask-airport-session';
function newSessionId() {
  return crypto.randomUUID().replace(/-/g, '').slice(0, 20);
}
function sessionId() {
  try {
    let id = sessionStorage.getItem(SESSION_KEY);
    if (!id) {
      id = newSessionId();
      sessionStorage.setItem(SESSION_KEY, id);
    }
    return id;
  } catch {
    return (sessionId.fallback ??= newSessionId());
  }
}

// Kiosk "start over": the next passenger gets a fresh chat session (no shared memory).
export function resetSession() {
  const id = newSessionId();
  try {
    sessionStorage.setItem(SESSION_KEY, id);
  } catch {
    sessionId.fallback = id;
  }
  sessionRegistered = false;
}

// One anonymous id per browser (not per tab), never shown to the user.
const USER_KEY = 'ask-airport-user';
export function userId() {
  try {
    let id = localStorage.getItem(USER_KEY);
    if (!id) {
      id = crypto.randomUUID();
      localStorage.setItem(USER_KEY, id);
    }
    return id;
  } catch {
    return (userId.fallback ??= crypto.randomUUID());
  }
}

// Errors carry the backend's own text ({ "error": "..." }) when there is one.
export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

async function request(path, options) {
  const res = await fetch(`${API_BASE}${path}`, options);
  if (!res.ok) {
    let message = '';
    try {
      message = (await res.json())?.error ?? '';
    } catch {
      /* no JSON body */
    }
    throw new ApiError(res.status, message || `HTTP ${res.status}`);
  }
  return res.json();
}

const postJson = (path, body) =>
  request(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });

// Register this tab's chat session with the user id once (best effort, never blocks a question).
let sessionRegistered = false;
function registerSession() {
  if (sessionRegistered) return;
  sessionRegistered = true;
  postJson('/session/', { session_uuid: sessionId(), user_uuid: userId() }).catch(() => {
    sessionRegistered = false;
  });
}

// "2026-07-30 14:03" -> "2026-07-30T14:03" (valid for <time dateTime> and Date parsing).
function isoish(value) {
  if (typeof value !== 'string') return '';
  return value.trim().replace(/^(\d{4}-\d{2}-\d{2})[ ](\d{2}:\d{2})/, '$1T$2');
}

// Shape-check the structured backend response. Missing optional fields stay
// missing (the UI shows "not provided"); nothing is filled in on the client.
function normalize(data) {
  if (typeof data?.answer !== 'string') throw new Error('Malformed response: no answer');
  const sources = Array.isArray(data.sources)
    ? data.sources
        .filter((s) => s && typeof s.title === 'string')
        .map((s, i) => ({
          ...s,
          id: s.id != null ? String(s.id) : String(i + 1),
          url: typeof s.url === 'string' ? s.url : '',
          last_updated: isoish(s.last_updated),
          attribution: s.attribution || undefined,
        }))
    : [];
  return {
    ...data,
    sources,
    fallback_contact: data.fallback_contact || undefined,
    guard: data.guard || undefined,
  };
}

/** @param {{question: string, lang: string, flight?: object}} req */
export async function ask({ question, lang, flight }) {
  if (USE_MOCK) {
    await new Promise((r) => setTimeout(r, MOCK_DELAY_MS));
    return normalize(structuredClone(pickMock(question, lang)));
  }

  if (BACKEND === 'chat') {
    const data = await postJson('/chat/', { question, session_uuid: sessionId() });
    return Array.isArray(data?.sources) ? normalize(data) : fromChatResponse(data);
  }

  registerSession();
  const body = { question, lang, session_uuid: sessionId() };
  if (flight) body.flight = flight;
  return normalize(await postJson('/ask', body));
}

// ---------- Personal flight timeline (/timeline) ----------
const TIMELINE_TIMEOUT_MS = 70_000;

/** @param {{flight: object, lang: string}} req  flight.number is required */
export async function timeline({ flight, lang }) {
  let data;
  if (USE_MOCK) {
    await new Promise((r) => setTimeout(r, MOCK_DELAY_MS * 2));
    data = structuredClone(mocks.timeline);
    if (data?.flight && flight?.number) data.flight.number = flight.number;
  } else {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), TIMELINE_TIMEOUT_MS);
    try {
      data = await request('/timeline', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ flight, lang }),
        signal: ctrl.signal,
      });
    } finally {
      clearTimeout(timer);
    }
  }
  if (!data || typeof data !== 'object' || !data.flight) throw new Error('Malformed timeline');
  const sources = normalize({ answer: '', sources: data.sources }).sources;
  return {
    ...data,
    open_now: Array.isArray(data.open_now) ? data.open_now : [],
    transport: Array.isArray(data.transport) ? data.transport : [],
    not_confirmed: Array.isArray(data.not_confirmed) ? data.not_confirmed.filter((x) => typeof x === 'string') : [],
    unverified: Array.isArray(data.unverified) ? data.unverified.filter((x) => typeof x === 'string') : [],
    sources,
  };
}

// ---------- "Show to staff" card (/staff-card) ----------
const STAFF_TIMEOUT_MS = 25_000;
const REG_RE = /^\d{3,4}\/\d{4}$/;

/**
 * Card for airport staff, generated by the backend from this tab's chat session.
 * Throws on any problem — the UI then falls back to its fixed phrasebook.
 * `question` scopes the card to the answer the button belongs to (not the whole session).
 * @param {{targetLang: string, lang: string, question?: string, flight?: object}} req
 */
export async function staffCard({ targetLang, lang, question, flight }) {
  let data;
  if (USE_MOCK) {
    await new Promise((r) => setTimeout(r, MOCK_DELAY_MS));
    data = structuredClone(mocks.staff_card?.[targetLang] ?? null);
  } else {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), STAFF_TIMEOUT_MS);
    try {
      const body = { session_uuid: sessionId(), target_lang: targetLang, lang };
      if (question) body.question = question;
      if (flight) body.flight = flight;
      data = await request('/staff-card', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
        signal: ctrl.signal,
      });
    } finally {
      clearTimeout(timer);
    }
  }
  const lines = Array.isArray(data?.lines)
    ? data.lines.filter((l) => l && typeof l.target === 'string' && l.target.trim() && typeof l.own === 'string')
    : [];
  if (!lines.length) throw new Error('Empty staff card');
  return {
    target_lang: data.target_lang ?? targetLang,
    lines: lines.map((l) => ({ target: l.target.trim(), own: l.own.trim() })),
    regulations: Array.isArray(data.regulations) ? data.regulations.filter((r) => REG_RE.test(String(r))) : [],
  };
}

// ---------- Passenger observations board (/community) ----------
export const AIRPORT_RE = /^[A-Za-z]{3}$/;

// Mock board: seeded from mocks.json (minutes_ago → posted_at at load), then kept in memory.
let mockBoard = null;
function board() {
  if (!mockBoard) {
    const now = Date.now();
    mockBoard = (mocks.community ?? []).map((p) => ({
      text: p.text,
      airport: p.airport,
      posted_at: new Date(now - p.minutes_ago * 60_000).toISOString(),
    }));
  }
  return mockBoard;
}

/** Newest first. @param {string} airport 3-letter IATA code */
export async function getCommunity(airport, limit = 50) {
  const code = airport.toUpperCase();
  if (USE_MOCK) {
    await new Promise((r) => setTimeout(r, 250));
    return board()
      .filter((p) => p.airport === code)
      .sort((a, b) => b.posted_at.localeCompare(a.posted_at))
      .slice(0, limit);
  }
  const data = await request(`/community?airport=${encodeURIComponent(code)}&limit=${limit}`);
  return Array.isArray(data) ? data.filter((p) => p && typeof p.text === 'string') : [];
}

/** @param {{text: string, airport: string}} post */
export async function postCommunity({ text, airport }) {
  const body = { text, airport: airport.toUpperCase(), user_uuid: userId() };
  if (USE_MOCK) {
    await new Promise((r) => setTimeout(r, 250));
    const post = { text: body.text, airport: body.airport, posted_at: new Date().toISOString() };
    board().push(post);
    return post;
  }
  return postJson('/community', body);
}
