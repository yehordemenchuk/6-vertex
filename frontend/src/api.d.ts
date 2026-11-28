import type { AskRequest, AskResponse } from './types';
export const USE_MOCK: boolean;
export const BACKEND: 'chat' | 'ask';
export function ask(req: AskRequest): Promise<AskResponse>;
