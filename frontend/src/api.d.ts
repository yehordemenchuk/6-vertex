import type { AskRequest, AskResponse, CommunityPost, StaffCardResponse, TimelineResponse } from './types';
export function timeline(req: { flight: object; lang: string }): Promise<TimelineResponse>;
export function staffCard(req: { targetLang: string; lang: string; question?: string; flight?: object }): Promise<StaffCardResponse>;
export const USE_MOCK: boolean;
export const BACKEND: 'chat' | 'ask';
export const AIRPORT_RE: RegExp;
export class ApiError extends Error {
  status: number;
}
export function userId(): string;
export function resetSession(): void;
export function ask(req: AskRequest): Promise<AskResponse>;
export function getCommunity(airport: string, limit?: number): Promise<CommunityPost[]>;
export function postCommunity(post: { text: string; airport: string }): Promise<CommunityPost>;
