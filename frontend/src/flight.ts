// Optional flight details the passenger enters; sent as `flight` in POST /ask.
// The frontend only collects and forwards facts — it never computes rights,
// distances or amounts from them.
export type Disruption = '' | 'delayed' | 'cancelled';

export type FlightForm = {
  number: string;
  date: string; // YYYY-MM-DD from <input type="date">
  from: string;
  to: string;
  disruption: Disruption;
  arrival_delay_hours: string;
};

export const EMPTY_FLIGHT: FlightForm = {
  number: '',
  date: '',
  from: '',
  to: '',
  disruption: '',
  arrival_delay_hours: '',
};

export type FlightPayload = {
  number?: string;
  date?: string;
  from?: string;
  to?: string;
  disruption?: 'delayed' | 'cancelled';
  arrival_delay_hours?: number;
};

// Only fields the passenger actually filled in; undefined when nothing is filled.
export function toPayload(f: FlightForm): FlightPayload | undefined {
  const p: FlightPayload = {};
  const clean = (s: string) => s.trim().toUpperCase().replace(/\s+/g, '');
  if (f.number.trim()) p.number = clean(f.number);
  if (f.date) p.date = f.date;
  if (f.from.trim()) p.from = clean(f.from);
  if (f.to.trim()) p.to = clean(f.to);
  if (f.disruption) p.disruption = f.disruption;
  const hours = Number(f.arrival_delay_hours);
  if (f.disruption === 'delayed' && f.arrival_delay_hours !== '' && Number.isFinite(hours) && hours >= 0) {
    p.arrival_delay_hours = hours;
  }
  return Object.keys(p).length ? p : undefined;
}
