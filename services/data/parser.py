"""Raw bytes -> JSON -> a match structure we can rely on. Nothing is written anywhere.

parse_match checks only the shape every later step depends on: metadata and
info objects, a match_id string, and a participants list. Data-quality rules
(placements, duplicates, checksums) belong to validator.py.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass


class ParseError(ValueError):
    """The raw bytes are not a usable Riot match."""


@dataclass(frozen=True)
class ParsedMatch:
    match_id: str
    data: dict           # Riot's JSON as parsed; never modified
    raw_sha256: str
    size: int

    @property
    def metadata(self) -> dict:
        return self.data["metadata"]

    @property
    def info(self) -> dict:
        return self.data["info"]

    @property
    def participants(self) -> list:
        return self.data["info"]["participants"]


def sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def parse_match(raw: bytes) -> ParsedMatch:
    try:
        data = json.loads(raw)
    except (ValueError, UnicodeDecodeError) as e:
        raise ParseError(f"invalid JSON: {e}") from None
    if not isinstance(data, dict):
        raise ParseError("top level is not a JSON object")
    metadata, info = data.get("metadata"), data.get("info")
    if not isinstance(metadata, dict):
        raise ParseError("metadata is missing")
    if not isinstance(info, dict):
        raise ParseError("info is missing")
    match_id = metadata.get("match_id")
    if not isinstance(match_id, str) or not match_id:
        raise ParseError("metadata.match_id is missing")
    if not isinstance(info.get("participants"), list):
        raise ParseError("info.participants is not a list")
    return ParsedMatch(match_id=match_id, data=data, raw_sha256=sha256(raw), size=len(raw))
