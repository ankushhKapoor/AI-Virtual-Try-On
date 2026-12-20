"""Classify catalog text into CatVTON's supported garment mask types."""

from __future__ import annotations

import logging
import os
import re
from typing import Optional

logger = logging.getLogger(__name__)

_OVERALL_PATTERN = re.compile(
    r"\b(?:dress(?:es)?|gown(?:s)?|jumpsuit(?:s)?|romper(?:s)?|playsuit(?:s)?|"
    r"one[ -]?piece|saree(?:s)?|sari(?:s)?|kaftan(?:s)?|kurti(?:s)?|kurta(?:s)?|"
    r"kurta[ -]?set(?:s)?|tunic(?:s)?|long[ -]?tops?|maxi(?:s)?|"
    r"salwar[ -]?suit(?:s)?|anarkali(?:s)?|lehenga(?:s)?|ethnic[ -]?suit(?:s)?|"
    r"co[ -]?ord(?:inate)?(?:[ -]?set)?s?|tracksuit(?:s)?)\b",
    re.IGNORECASE,
)
_ETHNIC_TOP_AND_BOTTOM_PATTERN = re.compile(
    r"\b(?:kurta(?:s)?|kurti(?:s)?)\b.{0,80}\b(?:pyjamas?|pajamas?|salwars?|"
    r"churidars?|(?:palaz+o+|plaz+o+)(?:s)?|shararas?|gharara(?:s)?|"
    r"dhoti(?:s)?|pants?|trousers?|leggings?)\b|"
    r"\b(?:pyjamas?|pajamas?|salwars?|churidars?|(?:palaz+o+|plaz+o+)(?:s)?|"
    r"shararas?|gharara(?:s)?|dhoti(?:s)?|pants?|trousers?|leggings?)\b.{0,80}"
    r"\b(?:kurta(?:s)?|kurti(?:s)?)\b",
    re.IGNORECASE,
)
_OUTER_PATTERN = re.compile(
    r"\b(?:jackets?|blazers?|coats?|bombers?|cardigans?|"
    r"hoodies?[ -]+with[ -]+zip(?:per)?|zip(?:[- ]?up|pered|per)?[ -]+hoodies?)\b",
    re.IGNORECASE,
)
_LOWER_PATTERN = re.compile(
    r"\b(?:jeans?|trousers?|pants?|shorts?|skirts?|leggings?|jeggings?|joggers?|"
    r"track[ -]?pants?|sweatpants?|chinos?|cargos?|culottes?|palazzos?|salwars?|"
    r"pyjamas?|pajamas?|dhoti(?:s)?)\b",
    re.IGNORECASE,
)
_UPPER_PATTERN = re.compile(
    r"\b(?:t[ -]?shirts?|shirts?|tops?|blouses?|"
    r"hoodies?|sweatshirts?|sweaters?|polos?|tees?)\b",
    re.IGNORECASE,
)
_LOWER_CATEGORY_PATTERN = re.compile(
    r"\b(?:bottoms?|lower[ -]?body|denim)\b",
    re.IGNORECASE,
)
SUPPORTED_CLOTH_TYPES = frozenset({"upper", "lower", "overall", "inner", "outer"})


def _jacket_type() -> str:
    configured = os.getenv("TRYON_JACKET_TYPE", "outer").strip().lower()
    return configured if configured in ("outer", "upper") else "outer"


def detect_garment_type(*values: object) -> Optional[str]:
    """Return overall/outer/lower/upper when catalog title or category is recognizable."""
    text = " ".join(str(value or "") for value in values)
    if _OVERALL_PATTERN.search(text) or _ETHNIC_TOP_AND_BOTTOM_PATTERN.search(text):
        return "overall"
    if _OUTER_PATTERN.search(text):
        return _jacket_type()
    if _LOWER_PATTERN.search(text) or _LOWER_CATEGORY_PATTERN.search(text):
        return "lower"
    if _UPPER_PATTERN.search(text):
        return "upper"
    return None


def resolve_garment_type(
    requested_type: Optional[str],
    *metadata: object,
) -> str:
    """Prefer an explicit valid cloth_type; otherwise guess from metadata or default to upper."""
    requested = str(requested_type or "").strip().lower()
    if requested:
        if requested in SUPPORTED_CLOTH_TYPES:
            logger.info(
                "Garment type resolved to '%s' from explicit request cloth_type (metadata=%r)",
                requested,
                metadata,
            )
            return requested
        logger.warning(
            "Ignoring unsupported explicit cloth_type=%r; falling back to metadata guess",
            requested_type,
        )

    detected = detect_garment_type(*metadata)
    if detected:
        logger.info(
            "Garment type resolved to '%s' from guessed metadata (metadata=%r)",
            detected,
            metadata,
        )
        return detected

    logger.info(
        "Garment type defaulted to 'upper' (requested=%r, metadata=%r)",
        requested_type,
        metadata,
    )
    return "upper"
