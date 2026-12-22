"""Dev tool for step 5.1: run S0 (intake) -> S1 (read) -> S2 (AI extraction) on one PDF.

    python -m scripts.try_reading ../samples/01_happy_path_apex_INV-0042.pdf
"""

import sys
from pathlib import Path

from app.extraction.gemini_client import extract_invoice
from app.extraction.pdf_reader import check_intake, read_pdf


def main() -> None:
    path = Path(sys.argv[1])
    data = path.read_bytes()

    intake = check_intake(data)
    print(f"S0 Intake : {'OK' if intake.ok else 'HOLD'}  sha256={intake.file_hash[:12]}...  {intake.file_size} bytes"
          + (f"  -> {intake.problem}" if intake.problem else ""))
    if not intake.ok:
        return

    read = read_pdf(data)
    print(f"S1 Read   : {'OK' if read.ok else 'HOLD'}  pages={read.page_count}  scanned={read.is_scanned}  "
          f"text_chars={len(read.text)}" + (f"  -> {read.problem}" if read.problem else ""))
    if not read.ok:
        return

    result = extract_invoice(data)
    for attempt in result.attempts:
        print(f"S2 Attempt: {attempt.model}  {'OK' if attempt.ok else 'FAILED'}  {attempt.duration_ms} ms"
              + (f"  -> {attempt.error}" if attempt.error else ""))
    if not result.ok:
        print("S2 Extract: HOLD (all models failed; fail closed)")
        return
    print(f"S2 Extract: OK via {result.model_used}")
    print(result.data.model_dump_json(indent=2))


if __name__ == "__main__":
    main()
