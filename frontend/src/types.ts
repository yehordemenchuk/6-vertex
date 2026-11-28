// The /ask contract from CLAUDE.md. Field names are fixed — never rename.
export type Status = 'answered' | 'unknown' | 'conflict' | 'refused';
export type Confidence = 'high' | 'medium' | 'low';

// attribution / confidence are required by the agreed contract, but the
// current /chat/ backend cannot supply them — the UI renders "not provided".
export type Source = {
  id: string;
  title: string;
  url: string;
  attribution?: string;
  last_updated: string; // ISO date — always rendered ('' = not provided)
  confidence?: Confidence;
  authority?: 'official' | 'secondary';
};

export type AskRequest = {
  question: string;
  lang: string;
  flight?: object;
};

// Only `answer` + `sources` are guaranteed by the base contract;
// everything else is additive and may be missing — degrade, never fabricate.
export type AskResponse = {
  answer: string;
  sources: Source[];
  status?: Status;
  lang?: string;
  fallback_contact?: string;
  guard?: string;
  coverage?: 'good' | 'partial' | 'none';
};
