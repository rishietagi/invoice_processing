"""Deterministic format validators for Indian business identifiers.

Used in two places:
  * seeding master data (refuse to load an invalid GSTIN/IFSC), and
  * S3 extraction validation (rule EXT-FORMAT): a GSTIN whose check digit fails
    was almost certainly misread, so the field is flagged instead of trusted.
"""

import re

_GSTIN_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"

# 2-digit state code + 10-char PAN + entity number + 'Z' + check character
_GSTIN_PATTERN = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")

# 4-letter bank code + literal '0' + 6-character branch code
_IFSC_PATTERN = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")


def normalise_gstin(value: str) -> str:
    return re.sub(r"\s+", "", value or "").upper()


def gstin_check_char(first_14: str) -> str:
    """Compute the GSTIN check character (mod-36, alternating weights 1 and 2)."""
    total = 0
    for index, char in enumerate(first_14):
        product = _GSTIN_CHARS.index(char) * (1 if index % 2 == 0 else 2)
        total += product // 36 + product % 36
    return _GSTIN_CHARS[(36 - total % 36) % 36]


def is_valid_gstin(value: str) -> bool:
    gstin = normalise_gstin(value)
    if not _GSTIN_PATTERN.match(gstin):
        return False
    return gstin_check_char(gstin[:14]) == gstin[14]


def gstin_state_code(value: str) -> str:
    return normalise_gstin(value)[:2]


def normalise_ifsc(value: str) -> str:
    return re.sub(r"[\s-]+", "", value or "").upper()


def is_valid_ifsc(value: str) -> bool:
    return bool(_IFSC_PATTERN.match(normalise_ifsc(value)))


def normalise_account_number(value: str) -> str:
    return re.sub(r"[\s-]+", "", value or "")
