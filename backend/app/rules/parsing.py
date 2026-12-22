"""Deterministic parsing and normalisation. The AI copies text as printed; this code
interprets it, so the interpretation is consistent, testable and explainable."""

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

_NUMBER = re.compile(r"^-?\d+(\.\d+)?$")
_CURRENCY_WORDS = re.compile(r"(?i)\b(?:inr|rupees|rs)\b\.?|₹")


def parse_amount(raw: str | None) -> Decimal | None:
    """'1,18,000.00' / 'Rs. 118000' / '₹ 70,398.80' -> Decimal. Unparseable -> None."""
    if raw is None:
        return None
    text = _CURRENCY_WORDS.sub("", str(raw)).replace(",", "").replace(" ", "").strip()
    if text.startswith("(") and text.endswith(")"):  # accounting negative
        text = "-" + text[1:-1]
    if not _NUMBER.match(text):
        return None
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


_DATE_FORMATS = (
    "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y", "%d-%m-%y", "%d/%m/%y", "%d.%m.%y",
    "%Y-%m-%d",
    "%d-%b-%Y", "%d %b %Y", "%d %b, %Y", "%d-%B-%Y", "%d %B %Y", "%d %B, %Y",
    "%b %d, %Y", "%B %d, %Y", "%b %d %Y", "%B %d %Y",
)


def parse_date(raw: str | None) -> date | None:
    """Indian invoices are day-first: '05-01-2027' is 5 January, never May 1."""
    if not raw:
        return None
    text = re.sub(r"(?<=\d)(st|nd|rd|th)\b", "", raw.strip(), flags=re.I)
    text = re.sub(r"\s+", " ", text)
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def normalise_doc_number(raw: str | None) -> str | None:
    """Invoice / PO numbers: 'INV-0042', 'inv 42', 'INV/042' -> 'INV42' (D-009).

    Split on separators, strip leading zeros of each numeric run, uppercase, join.
    Splitting first keeps 'INV-2026-0042' == 'INV-2026-42' without merging digit groups.
    """
    if not raw:
        return None
    tokens = [t for t in re.split(r"[\s\-/\\._#:]+", raw.upper()) if t]
    tokens = [re.sub(r"(?<!\d)0+(?=\d)", "", t) for t in tokens]
    return "".join(tokens) or None


_NAME_NOISE = {"pvt", "private", "ltd", "limited", "llp", "inc", "co", "company", "the", "and"}


def normalise_name(raw: str | None) -> str:
    """'Apex Office Supplies Pvt. Ltd.' == 'APEX OFFICE SUPPLIES PRIVATE LIMITED' -> 'apex office supplies'."""
    words = re.findall(r"[a-z0-9]+", (raw or "").lower())
    return " ".join(w for w in words if w not in _NAME_NOISE)


def normalise_currency(raw: str | None) -> str | None:
    if not raw:
        return None
    text = raw.strip().upper().replace(".", "")
    if text in {"INR", "RS", "₹", "RUPEES", "RUPEE", "INDIAN RUPEES"}:
        return "INR"
    return text


def squash(text: str | None) -> str:
    """Whitespace-insensitive, case-insensitive form for grounding string values."""
    return re.sub(r"\s+", "", text or "").upper()


_TEXT_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def numbers_in_text(text: str) -> set[Decimal]:
    """Every number printed in the PDF text layer, as values ('70,398.80' -> 70398.80)."""
    found: set[Decimal] = set()
    for token in _TEXT_NUMBER.findall(text or ""):
        try:
            found.add(Decimal(token.replace(",", "")))
        except InvalidOperation:
            continue
    return found
