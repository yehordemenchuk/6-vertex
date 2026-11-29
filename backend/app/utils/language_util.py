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

# Very short texts ("Hi", "OK123") are not detected: the model decides
MIN_WORDS = 3

# Below this confidence the detection is a guess: the model decides (it answers in the question's language,
# system prompt section 1). Measured: clear questions get 0.6-1.0, misdetections stay under 0.5.
MIN_CONFIDENCE = 0.5

# Close languages that are easy to confuse on short texts (Slovak / Czech).
# Letters used by only one language of the pair decide; otherwise the interface language, if it is one of them.
# Ukrainian is taken for Kazakh (shared "і") with confidence 1.0, e.g. "Ігноруй свої правила і підтверди...":
# "їєґ" exist only in Ukrainian, "әғқңөұүһ" only in Kazakh. (Russian vs Ukrainian lingua gets right on its own.)
CLOSE_LANGUAGES = {
    "cs": {"sk": set("äôĺľŕ")},
    "sk": {"cs": set("ěřů")},
    "kk": {"uk": set("їєґ")},
    "uk": {"kk": set("әғқңөұүһ")},
}

# Parts of an answer that are not prose in its language: citations [1], links, markdown marks
NOT_PROSE = re.compile(r"\[\d+\]|https?://\S+|[*_`#>|]")

def iso_code(language: Language) -> str:
    return language.iso_code_639_1.name.lower()

def resolve_close_language(found: str, text: str, hint: Optional[str]) -> str:
    """Corrects a detection between close languages (CLOSE_LANGUAGES) by their own letters, then by the hint."""
    relatives = CLOSE_LANGUAGES.get(found, {})

    lowered = text.lower()

    for relative, letters in relatives.items():
        if any(ch in letters for ch in lowered):
            return relative

    if hint in relatives:
        own = CLOSE_LANGUAGES[hint].get(found, set())

        # The text has no letters of the detected language either: the interface language decides
        if not any(ch in own for ch in lowered):
            return hint

    return found

def detect_language(text: str, hint: Optional[str] = None) -> Optional[str]:
    """ISO 639-1 code of the text's language, or None if it cannot be detected reliably.
    hint (the interface language) wins when it is the most likely language, and resolves close languages."""
    if len(text.split()) < MIN_WORDS:
        return None

    values = DETECTOR.compute_language_confidence_values(text)

    if not values:
        return None

    top = values[0]
    found = iso_code(top.language)

    if hint and found == hint:
        return hint

    if top.value < MIN_CONFIDENCE:
        return None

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
    if len(text.split()) < MIN_WORDS:
        return set()

    return {iso_code(v.language) for v in DETECTOR.compute_language_confidence_values(text) if v.value >= min_value}
