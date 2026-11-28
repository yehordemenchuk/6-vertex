// The /ask contract from CLAUDE.md. Field names are fixed — never rename.
export type Status = 'answered' | 'unknown' | 'conflict' | 'refused';
export type Confidence = 'high' | 'medium' | 'low';

// What kind of document a source is. Decides how its date is read:
// legal → the date of the legal text (age is meaningless); operational → age matters.
export type SourceKind = 'legal' | 'operational' | 'general';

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
  kind?: SourceKind; // additive; inferred from URL/title when missing
};

// Facts the assistant asks for to finish the answer; the UI offers an inline input.
export type FollowUpFact = 'flight_date';

// Passenger observations board (/community). Unverified by design.
export type CommunityPost = { text: string; airport: string; posted_at: string };
export type CommunityPostRequest = { text: string; airport: string; user_uuid?: string };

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
  coverage_note?: string; // additive: what exactly is not covered (backend text, shown verbatim)
  ask_for?: FollowUpFact[]; // additive: facts the answer needs from the passenger
};
