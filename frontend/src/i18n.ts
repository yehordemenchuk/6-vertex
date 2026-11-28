// All UI strings live here — EN + SK + UK. No hardcoded text in components.
export const LANGS = ['en', 'sk', 'uk'] as const;
export type Lang = (typeof LANGS)[number];
export const DEFAULT_LANG: Lang = 'en';

// Endonyms: each language is named in itself, whatever the current UI language.
export const LANG_NAMES: Record<Lang, string> = {
  en: 'English',
  sk: 'Slovenčina',
  uk: 'Українська',
};

const en = {
  languageLabel: 'Language',
  appTitle: 'Ask the Airport',
  tagline: 'Every answer has a receipt.',
  inputLabel: 'Your question',
  inputPlaceholder: 'e.g. Where is the pharmacy and when is it open?',
  send: 'Ask',
  you: 'You',
  assistant: 'Airport assistant',
  thinking: 'Looking it up…',
  conversation: 'Conversation',
  empty: 'Ask anything about the airport. Every answer shows its sources.',
  sources: 'Sources',
  noSources: 'No sources were returned for this answer — treat it as unverified.',
  lastUpdated: 'Last updated',
  dateUnknown: 'date not provided',
  notProvided: 'not provided',
  attribution: 'Attribution',
  confidenceHigh: 'High confidence',
  confidenceMedium: 'Medium confidence',
  confidenceLow: 'Low confidence',
  confidenceUnknown: 'Confidence not provided',
  official: 'Official source',
  opensNewTab: '(opens in a new tab)',
  invalidLink: 'link unavailable',
  networkError: 'Could not reach the assistant. This is a connection problem, not an answer.',
  retry: 'Try again',
};
type Dict = typeof en;

const sk: Dict = {
  languageLabel: 'Jazyk',
  appTitle: 'Opýtaj sa letiska',
  tagline: 'Každá odpoveď má svoj doklad.',
  inputLabel: 'Vaša otázka',
  inputPlaceholder: 'napr. Kde je lekáreň a kedy má otvorené?',
  send: 'Opýtať sa',
  you: 'Vy',
  assistant: 'Letiskový asistent',
  thinking: 'Hľadám…',
  conversation: 'Konverzácia',
  empty: 'Opýtajte sa čokoľvek o letisku. Každá odpoveď ukazuje svoje zdroje.',
  sources: 'Zdroje',
  noSources: 'K tejto odpovedi neprišli žiadne zdroje — považujte ju za neoverenú.',
  lastUpdated: 'Naposledy aktualizované',
  dateUnknown: 'dátum neuvedený',
  notProvided: 'neuvedené',
  attribution: 'Autorstvo',
  confidenceHigh: 'Vysoká istota',
  confidenceMedium: 'Stredná istota',
  confidenceLow: 'Nízka istota',
  confidenceUnknown: 'Istota neuvedená',
  official: 'Oficiálny zdroj',
  opensNewTab: '(otvorí sa na novej karte)',
  invalidLink: 'odkaz nedostupný',
  networkError: 'Nepodarilo sa spojiť s asistentom. Ide o problém s pripojením, nie o odpoveď.',
  retry: 'Skúsiť znova',
};

const uk: Dict = {
  languageLabel: 'Мова',
  appTitle: 'Запитай аеропорт',
  tagline: 'Кожна відповідь має підтвердження.',
  inputLabel: 'Ваше запитання',
  inputPlaceholder: 'напр. Де аптека і коли вона працює?',
  send: 'Запитати',
  you: 'Ви',
  assistant: 'Асистент аеропорту',
  thinking: 'Шукаю…',
  conversation: 'Розмова',
  empty: 'Запитайте будь-що про аеропорт. Кожна відповідь показує свої джерела.',
  sources: 'Джерела',
  noSources: 'Для цієї відповіді не надійшло джерел — вважайте її неперевіреною.',
  lastUpdated: 'Оновлено',
  dateUnknown: 'дату не вказано',
  notProvided: 'не вказано',
  attribution: 'Атрибуція',
  confidenceHigh: 'Висока впевненість',
  confidenceMedium: 'Середня впевненість',
  confidenceLow: 'Низька впевненість',
  confidenceUnknown: 'Впевненість не вказано',
  official: 'Офіційне джерело',
  opensNewTab: '(відкриється в новій вкладці)',
  invalidLink: 'посилання недоступне',
  networkError: "Не вдалося зв'язатися з асистентом. Це проблема з'єднання, а не відповідь.",
  retry: 'Спробувати ще раз',
};

export const dict: Record<Lang, Dict> = { en, sk, uk };
export type StringKey = keyof Dict;
export const t = (lang: Lang, key: StringKey): string => dict[lang][key];
