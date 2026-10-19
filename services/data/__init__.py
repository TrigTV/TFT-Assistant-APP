"""Compartment 3: the raw Riot archive normalized into a DuckDB database.

    raw JSON -> parser -> validator -> normalizer -> database (DuckDB) -> Parquet

Raw files are never modified; every table can be rebuilt from them.
"""

from .database import SchemaMismatch, TftDatabase
from .ingest import BuildStats, build_database
from .normalizer import NormalizedMatch, normalize_match
from .parser import ParsedMatch, ParseError, parse_match
from .schema import SCHEMA_VERSION
from .validator import INVALID, VALID, WARNING, ValidationResult, validate_match

__all__ = [
    "SCHEMA_VERSION", "TftDatabase", "SchemaMismatch", "build_database", "BuildStats",
    "parse_match", "ParsedMatch", "ParseError", "validate_match", "ValidationResult",
    "VALID", "WARNING", "INVALID", "normalize_match", "NormalizedMatch",
]
