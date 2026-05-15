"""Medical vocabulary and post-transcription correction.

Two jobs:
  1) Provide a list of `hotwords` to faster-whisper / a prompt to cloud
     backends. This boosts the language model toward terms a clinician
     actually uses.
  2) Post-process the transcript with rapidfuzz to correct obvious
     mis-hearings ("euthyroid" misheard as "you thyroid"), constrained
     to a small distance so we don't rewrite intent.

The seed vocabulary lives in resources/medical_terms.txt. Users can
extend it from the Settings dialog; their additions are merged in.
"""

from __future__ import annotations

import logging
import re
from importlib import resources
from pathlib import Path

from rapidfuzz import fuzz, process

from . import settings as settings_mod

log = logging.getLogger(__name__)


def _load_seed() -> list[str]:
    try:
        text = resources.files("medivoice.resources").joinpath("medical_terms.txt").read_text(
            encoding="utf-8"
        )
    except (FileNotFoundError, ModuleNotFoundError, AttributeError):
        # Dev checkout, before resources are packaged.
        here = Path(__file__).parent / "resources" / "medical_terms.txt"
        if here.exists():
            text = here.read_text(encoding="utf-8")
        else:
            return []
    return [line.strip() for line in text.splitlines() if line.strip() and not line.startswith("#")]


class Vocabulary:
    def __init__(self, settings: settings_mod.Settings) -> None:
        seed = _load_seed() if settings.medical_mode else []
        custom = list(settings.custom_vocabulary or [])
        # de-dup while preserving order, case-insensitive
        seen: set[str] = set()
        merged: list[str] = []
        for term in seed + custom:
            k = term.lower()
            if k not in seen:
                seen.add(k)
                merged.append(term)
        self.terms = merged
        self._lower_index = {t.lower(): t for t in merged}

    def hotwords(self, limit: int = 256) -> list[str]:
        return self.terms[:limit]

    # ---------------------------------------------------------- correction

    def correct(self, text: str, *, min_score: int = 92) -> str:
        """Replace obvious near-misses against the vocabulary.

        Only fires on single tokens (3+ letters) that are not already in
        the vocabulary. We require a tight similarity score so common
        English words aren't pulled toward medical terms.
        """
        if not text or not self.terms:
            return text

        def repl(m: re.Match[str]) -> str:
            tok = m.group(0)
            low = tok.lower()
            if len(low) < 4 or low in self._lower_index:
                return tok
            match = process.extractOne(low, self.terms, scorer=fuzz.ratio, score_cutoff=min_score)
            if not match:
                return tok
            best, _score, _idx = match
            # Preserve original casing (lead-cap, all-caps, lower).
            if tok.isupper():
                return best.upper()
            if tok[0].isupper():
                return best[:1].upper() + best[1:]
            return best

        return re.sub(r"[A-Za-z][A-Za-z\-']{2,}", repl, text)
