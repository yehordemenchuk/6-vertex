from typing import Optional

from langdetect import DetectorFactory, LangDetectException, detect_langs

# Language of the passenger's question, decided in code: the model is told which language to answer in,
# so switching the app language or a long history in another language cannot change it.

DetectorFactory.seed = 0  # langdetect is random by default; fixed seed = same result for the same text

# Very short texts ("Hi", "OK123") are detected unreliably: below these limits the model decides
MIN_WORDS = 3
MIN_PROBABILITY = 0.7

def detect_language(text: str) -> Optional[str]:
    """ISO 639-1 code of the text's language, or None if it cannot be detected reliably."""
    if len(text.split()) < MIN_WORDS:
        return None

    try:
        best = detect_langs(text)[0]
    except LangDetectException:
        return None

    return best.lang.split("-")[0] if best.prob >= MIN_PROBABILITY else None
