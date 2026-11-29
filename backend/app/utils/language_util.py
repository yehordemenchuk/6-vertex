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

# Below this confidence the code does not decide the language: the model does (it answers in the language
# of the question, system prompt section 1), and nothing about the language is forced on it.
MIN_CONFIDENCE = 0.8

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
    "uk": {"ru": set("ыэъё")},
    "ru": {"uk": set("іїєґ")},
}

# Languages whose texts always contain some of their own letters. Without them the detection is wrong:
# Ukrainian is taken for Kazakh (shared "і") with confidence up to 1.0 ("Мій рейс скасували, що мені робити?"),
# and the model then answered in Kazakh. Such a detection is skipped and the next candidate is taken.
REQUIRED_LETTERS = {
    "kk": set("әғқңөұүһ"),
}

# Who gets the confidence of a detection without its required letters: lingua gives such a Ukrainian sentence
# kk 1.0 and uk 0.0, so there is no next candidate to take. The first relative whose letters are in the text.
REPLACED_BY = {
    "kk": [("be", set("ў")), ("uk", set("іїєґ"))],
}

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

def resolve_close_language(found: str, text: str, hint: Optional[str]) -> str:
    """Corrects a detection between close languages (CLOSE_LANGUAGES) by letters that exist only in a relative.
    The hint only chooses when the text has letters of several relatives."""
    relatives = CLOSE_LANGUAGES.get(found, {})

    lowered = text.lower()

    by_letters = [relative for relative, letters in relatives.items() if any(ch in letters for ch in lowered)]

    if hint in by_letters:
        return hint

    return by_letters[0] if by_letters else found

def replacement(code: str, text: str) -> Optional[str]:
    lowered = text.lower()

    return next((relative for relative, letters in REPLACED_BY.get(code, []) if any(ch in letters for ch in lowered)),
                None)

def candidates(text: str) -> list[tuple[str, float]]:
    """(language, confidence) from the most likely, with impossible detections replaced or left out."""
    result = []

    for value in confidence_values(text):
        code = iso_code(value.language)

        if not possible(code, text):
            code = replacement(code, text)

        if code and code not in [c for c, _ in result]:
            result.append((code, value.value))

    return result

def possible(code: str, text: str) -> bool:
    """False if the language always uses letters of its own (REQUIRED_LETTERS) and the text has none."""
    letters = REQUIRED_LETTERS.get(code)

    return letters is None or any(ch in letters for ch in text.lower())

def detect_language(text: str, hint: Optional[str] = None) -> Optional[str]:
    """ISO 639-1 code of the text's language, or None if it cannot be detected reliably.
    Below MIN_CONFIDENCE the model decides."""
    if not text.strip():
        return None

    values = candidates(text)

    if not values or values[0][1] < MIN_CONFIDENCE:
        return None

    return resolve_close_language(values[0][0], text, hint)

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

    return {code for code, value in candidates(text) if value >= min_value}

def best_guess_language(text: str) -> Optional[str]:
    """The most likely language even when uncertain: the target when an answer must be rewritten
    and the question's language could not be decided."""
    if not has_words(text):
        return None

    values = candidates(text)

    return values[0][0] if values else None
