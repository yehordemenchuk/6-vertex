// Bridge for the current backend: POST /chat/ returns only { answer: string },
// with sources written as text at the end (system prompt, section 10):
//
//   Sources:
//   [1] Title — URL — official | secondary | open data — updated: YYYY-MM-DD HH:MM — checked: …
//
// We lift that block into Source[] so the UI can render receipts.
// Rules: the answer body is never reworded; only the trailing Sources block is
// moved into cards. Fields the text does not carry (confidence, attribution)
// stay undefined — never fabricated. If parsing finds nothing, the full answer
// is returned untouched.
// TEMPORARY: replace with structured `sources` from the backend.

import type { AskResponse, Source } from './types';

// The model may translate the heading or wrap it in markdown.
const HEADING_RE =
  /^[ \t]*(?:#{1,6}[ \t]*)?(?:\*\*|__)?(?:sources|zdroje|джерела|источники)(?:\*\*|__)?[ \t]*:?[ \t]*(?:\*\*|__)?[ \t]*:?[ \t]*$/gim;
const ITEM_RE = /^[ \t]*(?:[-*][ \t]*)?\[(\d+)\][ \t]*(.+)$/;
const URL_RE = /https?:\/\/[^\s<>()\]]+[^\s<>()\].,;:!?'"—–]/;
const MD_LINK_RE = /\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/;
const DATE_RE = /(\d{4}-\d{2}-\d{2})(?:[ T](\d{2}:\d{2}))?/;
const SEP_RE = /\s+[—–|-]\s+/;

function cleanTitle(s: string): string {
  return s
    .replace(/[*_`]/g, '')
    .replace(/^[\s—–|:-]+|[\s—–|:-]+$/g, '')
    .trim();
}

function parseAuthority(meta: string): Source['authority'] {
  if (/\bofficial\b/i.test(meta) && !/\bnot official\b/i.test(meta)) return 'official';
  if (/\bsecondary\b/i.test(meta)) return 'secondary';
  // "open data" is its own category in the prompt — not official, not marked.
  return undefined;
}

function parseUpdated(meta: string): string {
  // Prefer the date after "updated"/"published"; never use the "checked" date.
  const labelled = meta.match(/(?:updated|published)[^:\d]*:?\s*(\d{4}-\d{2}-\d{2}(?:[ T]\d{2}:\d{2})?)/i);
  const raw = labelled?.[1] ?? meta.replace(/checked\s*:?[^—–|]*/gi, '').match(DATE_RE)?.[0];
  if (!raw) return '';
  const m = raw.match(DATE_RE)!;
  return m[2] ? `${m[1]}T${m[2]}` : m[1];
}

export function parseSourceLine(n: string, rest: string): Source {
  let title = '';
  let url = '';
  let meta = rest;

  const md = rest.match(MD_LINK_RE);
  if (md) {
    title = md[1];
    url = md[2];
    meta = rest.replace(md[0], ' ');
  } else {
    const u = rest.match(URL_RE);
    if (u) {
      url = u[0];
      title = rest.slice(0, u.index);
      meta = rest.slice((u.index ?? 0) + u[0].length);
    } else {
      const parts = rest.split(SEP_RE);
      title = parts[0];
      meta = parts.slice(1).join(' — ');
    }
  }

  return {
    id: `src-${n}`,
    title: cleanTitle(title) || `[${n}]`,
    url,
    last_updated: parseUpdated(meta),
    authority: parseAuthority(meta),
    // Not present in the text format — left undefined on purpose.
    confidence: undefined,
    attribution: undefined,
  };
}

export function splitAnswer(text: string): { answer: string; sources: Source[] } {
  const headings = [...text.matchAll(HEADING_RE)];
  const last = headings.at(-1);
  if (!last || last.index === undefined) return { answer: text, sources: [] };

  const block = text.slice(last.index + last[0].length);
  const sources: Source[] = [];
  for (const line of block.split(/\r?\n/)) {
    const m = line.match(ITEM_RE);
    if (m) sources.push(parseSourceLine(m[1], m[2]));
  }

  // Nothing recognisable after the heading → leave the answer exactly as sent.
  if (sources.length === 0) return { answer: text, sources: [] };
  return { answer: text.slice(0, last.index).trimEnd(), sources };
}

export function fromChatResponse(data: unknown): AskResponse {
  const answer = (data as { answer?: unknown })?.answer;
  if (typeof answer !== 'string') throw new Error('Malformed /chat response');
  // status / lang / fallback_contact / guard / coverage: backend does not send them yet.
  return splitAnswer(answer);
}
