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
  if (has(q, 'open at night', 'v noci', 'вночі', 'уночі')) return mocks.conflict;
  if (has(q, 'left luggage', 'batožin', 'багаж')) return mocks.unknown;
  if (has(q, 'flight date is', 'dátum môjho letu', 'дата мого рейсу')) return mocks.rights_dated;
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

async function postJson(path, body) {
  const res = await fetch(`${API_BASE}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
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

  const body = { question, lang, session_uuid: sessionId() };
  if (flight) body.flight = flight;
  return normalize(await postJson('/ask', body));
}
