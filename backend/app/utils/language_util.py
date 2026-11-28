import re
from typing import Iterable, Optional

from langdetect import DetectorFactory, LangDetectException, detect_langs
from langdetect.detector_factory import init_factory

# Language of the passenger's question, decided in code: the model is told which language to answer in,
# so switching the app language or a long history in another language cannot change it.
# The answer is checked against it after the model answered (see Chain.get_agent_response).

DetectorFactory.seed = 0  # langdetect is random by default; fixed seed = same result for the same text

# langdetect loads its language profiles lazily on the first call, and not thread-safely:
# parallel requests could read a half-loaded factory and get wrong codes (uk -> bg, sk -> af).
# Loading them once at import, before any request thread exists, avoids that.
init_factory()

# Very short texts ("Hi", "OK123") are detected unreliably: below these limits the model decides
MIN_WORDS = 3
MIN_PROBABILITY = 0.7

# Close languages that langdetect confuses on short texts (a Slovak question detected as Czech with 0.99999).
# Letters used by only one language of the pair decide; otherwise the interface language, if it is one of them.
CLOSE_LANGUAGES = {
    "cs": {"sk": set("äôĺľŕ")},
    "sk": {"cs": set("ěřů")},
}

# Parts of an answer that are not prose in its language: citations [1], links, markdown marks
NOT_PROSE = re.compile(r"\[\d+\]|https?://\S+|[*_`#>|]")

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
    hint (the interface language) only resolves close languages, see CLOSE_LANGUAGES."""
    if len(text.split()) < MIN_WORDS:
        return None

    try:
        best = detect_langs(text)[0]
    except LangDetectException:
        return None

    if best.prob < MIN_PROBABILITY:
        return None

    return resolve_close_language(best.lang.split("-")[0], text, hint)

def detect_answer_language(answer: str, hint: Optional[str] = None) -> Optional[str]:
    """Language of the assistant's answer, without citations, links and markdown."""
    return detect_language(NOT_PROSE.sub(" ", answer), hint)

def language_allowed(answer_lang: Optional[str], allowed: Iterable[Optional[str]]) -> bool:
    """True if the answer is in one of the allowed languages, or its language cannot be detected."""
    return answer_lang is None or answer_lang in {lang for lang in allowed if lang}
