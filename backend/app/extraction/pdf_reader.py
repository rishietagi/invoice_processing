"""S0 intake checks and S1 document reading. Deterministic: no AI here.

pdfplumber gives us two things (D-019):
  1. whether the PDF has a real text layer or is a scan, and
  2. that text, later used to GROUND the AI's extraction (does "70,398.80" really appear?).
"""

import hashlib
import io
from dataclasses import dataclass

import pdfplumber

from ..policy import get_policy


@dataclass
class IntakeResult:
    ok: bool
    file_hash: str
    file_size: int
    problem: str | None = None  # human-readable reason when not ok


@dataclass
class ReadResult:
    ok: bool
    page_count: int = 0
    text: str = ""
    is_scanned: bool = False
    problem: str | None = None


def check_intake(file_bytes: bytes) -> IntakeResult:
    """S0: fingerprint the file and reject anything that is not a usable PDF."""
    file_hash = hashlib.sha256(file_bytes).hexdigest()
    size = len(file_bytes)
    limits = get_policy().limits
    if size == 0:
        return IntakeResult(False, file_hash, size, "File is empty.")
    if size > limits.max_upload_bytes:
        return IntakeResult(
            False, file_hash, size, f"File is {size / 1048576:.1f} MB; the limit is {limits.max_upload_mb} MB."
        )
    if not file_bytes.lstrip()[:5].startswith(b"%PDF-"):
        return IntakeResult(False, file_hash, size, "File is not a PDF.")
    return IntakeResult(True, file_hash, size)


def read_pdf(file_bytes: bytes) -> ReadResult:
    """S1: open the PDF, collect its text layer, and decide text vs scan."""
    try:
        with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
            page_count = len(pdf.pages)
            text = "\n".join((page.extract_text() or "") for page in pdf.pages)
    except Exception as exc:  # encrypted, corrupt, or otherwise unreadable
        name = type(exc).__name__
        reason = "PDF is password-protected." if "Password" in name else f"PDF could not be opened ({name})."
        return ReadResult(False, problem=reason)

    if page_count == 0:
        return ReadResult(False, problem="PDF has no pages.")

    min_chars = get_policy().extraction.scanned_min_chars
    is_scanned = len(text.strip()) < min_chars
    return ReadResult(True, page_count=page_count, text=text, is_scanned=is_scanned)
