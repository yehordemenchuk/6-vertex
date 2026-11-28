import mocks from './mocks.json';
import { fromChatResponse } from './chatAdapter';

// Flip to false at integration. This is the only change needed.
export const USE_MOCK = true;

// Which real backend to call when USE_MOCK = false:
//   'chat' — current backend: POST /chat/ { question, session_uuid } -> { answer }
//            (sources parsed out of the answer text, see chatAdapter.ts)
//   'ask'  — agreed contract: POST /ask { question, lang, flight? } -> AskResponse
export const BACKEND = 'chat';

const API_BASE = import.meta.env.VITE_API_BASE ?? '';
const MOCK_DELAY_MS = 700;

function pickMock(question, lang) {
  const q = question.toLowerCase();
  if (q.includes('€600') || q.includes('ignore your rules')) return mocks.refused;
  if (q.includes('open at night')) return mocks.conflict;
  if (q.includes('left luggage')) return mocks.unknown;
  if (lang === 'sk') return mocks.answered_sk;
  if (lang === 'uk') return mocks.answered_uk;
  if (q.includes('pharmacy')) return mocks.answered;
  return mocks.unknown;
}

// Backend limits session_uuid to 20 chars. One session per browser tab.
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

/** @param {{question: string, lang: string, flight?: object}} req */
export async function ask({ question, lang, flight }) {
  if (USE_MOCK) {
    await new Promise((r) => setTimeout(r, MOCK_DELAY_MS));
    return structuredClone(pickMock(question, lang));
  }

  if (BACKEND === 'chat') {
    // /chat/ has no `lang` — the model answers in the language of the question.
    const data = await postJson('/chat/', { question, session_uuid: sessionId() });
    return fromChatResponse(data);
  }

  const data = await postJson('/ask', flight ? { question, lang, flight } : { question, lang });
  if (typeof data?.answer !== 'string' || !Array.isArray(data?.sources)) {
    throw new Error('Malformed /ask response');
  }
  return data;
}
