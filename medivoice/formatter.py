"""Post-process raw Whisper text into clinically-formatted prose.

Whisper produces capitalized, punctuated English at the segment level, but
the boundary between segments is messy and Whisper happily writes
"5 milligrams per deciliter" where a clinician wants "5 mg/dL". This
module collapses spoken numerics, normalizes units, and handles the
trailing-space rule that lets dictation flow naturally into prose.
"""

from __future__ import annotations

import re

# Map common spoken units to canonical clinical abbreviations. Order matters —
# longer phrases must be tried before shorter ones.
_UNIT_REPLACEMENTS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bmillimeters of mercury\b", re.I), "mmHg"),
    (re.compile(r"\bmilligrams per deciliter\b", re.I), "mg/dL"),
    (re.compile(r"\bmicrograms per milliliter\b", re.I), "mcg/mL"),
    (re.compile(r"\bmilliequivalents per liter\b", re.I), "mEq/L"),
    (re.compile(r"\bmilliosmoles per kilogram\b", re.I), "mOsm/kg"),
    (re.compile(r"\bmilligrams\b", re.I), "mg"),
    (re.compile(r"\bmicrograms\b", re.I), "mcg"),
    (re.compile(r"\bnanograms\b", re.I), "ng"),
    (re.compile(r"\bmilliliters\b", re.I), "mL"),
    (re.compile(r"\bbeats per minute\b", re.I), "bpm"),
    (re.compile(r"\bbreaths per minute\b", re.I), "breaths/min"),
    (re.compile(r"\bdegrees? celsius\b", re.I), "°C"),
    (re.compile(r"\bdegrees? fahrenheit\b", re.I), "°F"),
]

# "five point five" -> "5.5". Whisper usually already does this for digits,
# but spoken-word numbers slip through, especially on short utterances.
_WORD_NUMS = {
    "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4",
    "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
    "ten": "10",
}


def _words_to_digits(text: str) -> str:
    def repl(m: re.Match[str]) -> str:
        w = m.group(0).lower()
        return _WORD_NUMS.get(w, m.group(0))
    return re.sub(r"\b(?:" + "|".join(_WORD_NUMS) + r")\b", repl, text, flags=re.I)


def _smart_punctuation(text: str) -> str:
    # "comma" / "period" / etc. as literal spoken punctuation. Whisper inserts
    # real punctuation most of the time, but voice commands fall through here.
    rules = [
        (r"\s+,", ","),
        (r"\s+\.", "."),
        (r"\s+;", ";"),
        (r"\s+:", ":"),
        (r"\s+\?", "?"),
        (r"\s+!", "!"),
    ]
    for pat, repl in rules:
        text = re.sub(pat, repl, text)
    return text


def _capitalize_sentences(text: str) -> str:
    # Capitalize the first alphabetic char after a sentence terminator.
    def repl(m: re.Match[str]) -> str:
        return m.group(1) + m.group(2).upper()
    text = re.sub(r"(^|[.!?]\s+)([a-z])", repl, text)
    return text


def format_transcript(
    text: str,
    *,
    auto_capitalize: bool = True,
    smart_punctuation: bool = True,
    medical_units: bool = True,
) -> str:
    text = text.strip()
    if not text:
        return text

    if medical_units:
        for pat, repl in _UNIT_REPLACEMENTS:
            text = pat.sub(repl, text)
        text = _words_to_digits(text)

    if smart_punctuation:
        text = _smart_punctuation(text)

    if auto_capitalize:
        text = _capitalize_sentences(text)

    return text


def with_leading_space(text: str, *, prior_ended_with_terminator: bool) -> str:
    """Decide whether to prepend a space so successive utterances flow.

    Caller tracks whether the most recently injected chunk ended with a
    sentence terminator. If it did, we add a space (and the next sentence
    is already capitalized). If not, we still add a space so words don't
    glue together.
    """
    if not text:
        return text
    if text[0] in " \n\t":
        return text
    return (" " if prior_ended_with_terminator or True else "") + text
