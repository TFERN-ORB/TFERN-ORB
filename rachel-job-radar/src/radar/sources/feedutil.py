"""Small helpers for XML feeds (RSS, Personio)."""
from __future__ import annotations

import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone
from typing import Optional


def parse_xml(text: str) -> ET.Element:
    return ET.fromstring(text.encode("utf-8") if isinstance(text, str) else text)


def strip_ns(el: ET.Element) -> ET.Element:
    """Drop XML namespaces so tags read as plain names (tt:city -> city)."""
    for e in el.iter():
        if isinstance(e.tag, str) and "}" in e.tag:
            e.tag = e.tag.split("}", 1)[1]
    return el


def text(el: Optional[ET.Element], path: str, default: str = "") -> str:
    found = el.find(path) if el is not None else None
    return (found.text or "").strip() if found is not None and found.text else default


def rfc822(value: str) -> Optional[datetime]:
    try:
        return parsedate_to_datetime(value).astimezone(timezone.utc).replace(microsecond=0)
    except (TypeError, ValueError, IndexError):
        return None
