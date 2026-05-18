from __future__ import annotations

import re

from ..models.candidate import SpeakerCandidate

_UK_TERMS = {
    "united kingdom", "uk", "u.k.", "england", "scotland", "wales",
    "northern ireland", "great britain", "britain",
    "london", "manchester", "birmingham", "edinburgh", "bristol",
    "leeds", "glasgow", "sheffield", "liverpool", "newcastle",
    "nottingham", "cambridge", "oxford", "brighton", "reading",
    "cardiff", "belfast", "coventry", "leicester", "southampton",
    "yorkshire", "midlands", "cornwall", "devon", "surrey",
    "kent", "essex", "hertfordshire", "hampshire", "dorset",
    "suffolk", "norfolk", "lincolnshire", "staffordshire",
    "warwickshire", "berkshire", "buckinghamshire", "oxfordshire",
}

_DIRECTIONAL_PREFIX = re.compile(
    r'\b(?:new|north|south|east|west|northern|southern|eastern|western)\s+$',
    re.IGNORECASE,
)


def _matches_uk(text: str) -> tuple[bool, str]:
    """Returns (matched, matched_term)."""
    text_lower = text.lower()
    for term in sorted(_UK_TERMS, key=len, reverse=True):
        pattern = re.compile(r'\b' + re.escape(term) + r'\b', re.IGNORECASE)
        for m in pattern.finditer(text_lower):
            prefix = text_lower[:m.start()]
            if _DIRECTIONAL_PREFIX.search(prefix):
                continue
            return True, term
    return False, ""


def is_uk_speaker(candidate: SpeakerCandidate) -> bool:
    combined = " ".join(filter(None, [candidate.bio_raw, candidate.location_hint]))
    matched, term = _matches_uk(combined)
    if matched:
        candidate.location_hint = term
    return matched
