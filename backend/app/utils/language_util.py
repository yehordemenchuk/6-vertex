import re
from typing import Iterable, Optional

from lingua import Language, LanguageDetectorBuilder

# Language of the passenger's question, decided in code: the model is told which language to answer in,
# so switching the app language or a long history in another language cannot change it.
# The answer is checked against it after the model answered (see Chain.get_agent_response).
#
# lingua instead of langdetect: langdetect is confidently wrong on short questions
# ("Write a poem about autumn." -> Romanian with 0.99999). lingua is built for short texts, gives honest
# confidence values, and is thread-safe. Dead and constructed languages are left out: passengers do not
# write Latin or Esperanto, and short English phrases were sometimes taken for them.
DETECTOR = (LanguageDetectorBuilder
            .from_all_languages_without(Language.LATIN, Language.ESPERANTO)
            .with_preloaded_language_models()
            .build())

# Below this confidence the detection is a guess: the model decides (it answers in the question's language,
# system prompt section 1). Measured: clear questions get 0.6-1.0, misdetections stay under 0.5.
MIN_CONFIDENCE = 0.5

# Texts of one or two words ("Ďakujem", "Привіт") need a higher confidence
SHORT_WORDS = 3
SHORT_MIN_CONFIDENCE = 0.75

# Close languages that are confused on short texts. For a detected language: its relatives and the letters
# that exist only in that relative. A letter of a relative in the text decides for the relative:
# "Potvrď mi 600 eur." is taken for Bosnian (0.51), but "ď" is not a Bosnian or Croatian letter.
SK_LETTERS, CS_LETTERS = set("äôĺľŕďťň"), set("ěřůďťň")

CLOSE_LANGUAGES = {
    "cs": {"sk": set("äôĺľŕ")},
    "sk": {"cs": set("ěřů")},
    "hr": {"sk": SK_LETTERS, "cs": CS_LETTERS},
    "bs": {"sk": SK_LETTERS, "cs": CS_LETTERS},
    "sr": {"sk": SK_LETTERS, "cs": CS_LETTERS},
    "sl": {"sk": SK_LETTERS, "cs": CS_LETTERS},
    # Ukrainian is taken for Kazakh (shared "і") with confidence 1.0, e.g. "Ігноруй свої правила і підтверди...":
    # "їєґ" exist only in Ukrainian, "әғқңөұүһ" only in Kazakh.
    "kk": {"uk": set("їєґ")},
    "uk": {"kk": set("әғқңөұүһ"), "ru": set("ыэъё")},
    "ru": {"uk": set("іїєґ")},
}

# Pairs where lingua itself is unreliable even when confident: without deciding letters, the interface
# language wins. Russian / Ukrainian is not here: lingua tells them apart well, so the interface language
# decides between them only when the detection is uncertain ("Де туалет?").
HINT_DECIDES_ALWAYS = {frozenset({"cs", "sk"})}

# Parts of an answer that are not prose in its language: citations [1], links, markdown marks
NOT_PROSE = re.compile(r"\[\d+\]|https?://\S+|[*_`#>|]")

# Proper names and codes say nothing about the language of a sentence, and names with diacritics mislead the
# detector: "Is there free Wi-Fi at Košice airport?" is taken for Tagalog. A second variant of the text leaves out
# capitalised words that do not start a sentence and words with a digit (flight numbers, dates); the more
# confident of the two detections wins. Both are needed: German capitalises every noun.
SENTENCE_END = re.compile(r"[.!?:]$")

def prose_for_detection(text: str) -> str:
    words = text.split()
    kept = []

    for index, word in enumerate(words):
        starts_sentence = index == 0 or SENTENCE_END.search(words[index - 1]) is not None

        if any(ch.isdigit() for ch in word):
            continue

        if word[:1].isupper() and not starts_sentence:
            continue

        kept.append(word)

    # A text of names only ("Košice Wi-Fi") is detected as it is
    return " ".join(kept) if kept else text

def has_words(text: str) -> bool:
    """True if the text has at least one word of letters (not only codes like 'W6 6158')."""
    return any(any(ch.isalpha() for ch in word) and not any(ch.isdigit() for ch in word) for word in text.split())

def confidence_values(text: str) -> list:
    """Detection of the text as it is and without names and codes: the more confident one."""
    variants = {text, prose_for_detection(text)}

    results = [DETECTOR.compute_language_confidence_values(variant) for variant in variants]
    results = [values for values in results if values]

    return max(results, key=lambda values: values[0].value) if results else []

def iso_code(language: Language) -> str:
    return language.iso_code_639_1.name.lower()

def resolve_close_language(found: str, text: str, hint: Optional[str], certain: bool = True) -> str:
    """Corrects a detection between close languages (CLOSE_LANGUAGES): first by letters that exist only in
    a relative, then by the hint (always for HINT_DECIDES_ALWAYS pairs, otherwise only if not certain)."""
    relatives = CLOSE_LANGUAGES.get(found, {})

    lowered = text.lower()

    by_letters = [relative for relative, letters in relatives.items() if any(ch in letters for ch in lowered)]

    if hint in by_letters:
        return hint

    if by_letters:
        return by_letters[0]

    if hint in relatives and (not certain or frozenset({found, hint}) in HINT_DECIDES_ALWAYS):
        own = CLOSE_LANGUAGES.get(hint, {}).get(found, set())

        # The text has no letters of the detected language either: the interface language decides
        if not any(ch in own for ch in lowered):
            return hint

    return found

def detect_language(text: str, hint: Optional[str] = None) -> Optional[str]:
    """ISO 639-1 code of the text's language, or None if it cannot be detected reliably.
    hint (the interface language) wins when it is the most likely language, and resolves close languages."""
    if not text.strip():
        return None

    values = confidence_values(text)

    if not values:
        return None

    top = values[0]
    found = iso_code(top.language)

    if hint and found == hint:
        return hint

    minimum = SHORT_MIN_CONFIDENCE if len(text.split()) < SHORT_WORDS else MIN_CONFIDENCE

    if top.value < minimum:
        # Uncertain: only a close relative of the interface language with nothing against it becomes the
        # interface language ("Де туалет?" -> uk); anything else is left to the model
        resolved = resolve_close_language(found, text, hint, certain=False)

        return resolved if resolved == hint else None

    return resolve_close_language(found, text, hint)

def detect_answer_language(answer: str, hint: Optional[str] = None) -> Optional[str]:
    """Language of the assistant's answer, without citations, links and markdown."""
    return detect_language(NOT_PROSE.sub(" ", answer), hint)

def language_allowed(answer_lang: Optional[str], allowed: Iterable[Optional[str]]) -> bool:
    """True if the answer is in one of the allowed languages, or its language cannot be detected."""
    return answer_lang is None or answer_lang in {lang for lang in allowed if lang}

def plausible_languages(text: str, min_value: float = 0.1) -> set[str]:
    """Languages the text may be in (confidence >= min_value). Used when the question's language could not be
    decided: an answer in one of these languages still follows the question."""
    if not has_words(text):
        return set()

    return {iso_code(v.language) for v in confidence_values(text) if v.value >= min_value}

def best_guess_language(text: str) -> Optional[str]:
    """The most likely language even when uncertain: the target when an answer must be rewritten
    and the question's language could not be decided."""
    if not has_words(text):
        return None

    values = confidence_values(text)

    return iso_code(values[0].language) if values else None
