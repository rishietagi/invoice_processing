from datetime import date
from decimal import Decimal

import pytest

from app.formatting import fmt_inr
from app.rules.parsing import normalise_doc_number, normalise_name, numbers_in_text, parse_amount, parse_date
from app.validators import is_valid_gstin, is_valid_ifsc


@pytest.mark.parametrize("raw, expected", [
    ("1,18,000.00", Decimal("118000.00")),
    ("₹ 70,398.80", Decimal("70398.80")),
    ("Rs. 500", Decimal("500")),
    ("INR 1,234.5", Decimal("1234.5")),
    ("(250.00)", Decimal("-250.00")),
    ("12 boxes", None),
    ("", None),
    (None, None),
])
def test_parse_amount(raw, expected):
    assert parse_amount(raw) == expected


@pytest.mark.parametrize("raw, expected", [
    ("05-01-2027", date(2027, 1, 5)),  # day-first: 5 January, never May 1
    ("15/12/2026", date(2026, 12, 15)),
    ("15.12.2026", date(2026, 12, 15)),
    ("15-Dec-2026", date(2026, 12, 15)),
    ("15th December 2026", date(2026, 12, 15)),
    ("December 15, 2026", date(2026, 12, 15)),
    ("2026-12-15", date(2026, 12, 15)),
    ("31-02-2026", None),
    ("next Tuesday", None),
])
def test_parse_date_is_day_first(raw, expected):
    assert parse_date(raw) == expected


@pytest.mark.parametrize("a, b", [
    ("INV-0042", "INV42"),
    ("inv 42", "INV-042"),
    ("INV/0042", "INV.42"),
    ("INV-2026-0042", "INV-2026-42"),
    ("PO-4471", "po 4471"),
])
def test_disguised_numbers_normalise_equal(a, b):
    assert normalise_doc_number(a) == normalise_doc_number(b)


def test_distinct_numbers_stay_distinct():
    assert normalise_doc_number("INV-2026-0042") != normalise_doc_number("INV-20260-042")
    assert normalise_doc_number("INV-0042") != normalise_doc_number("INV-0043")


def test_vendor_name_normalisation():
    assert normalise_name("Apex Office Supplies Pvt. Ltd.") == normalise_name("APEX OFFICE SUPPLIES PRIVATE LIMITED")


def test_numbers_in_text_reads_indian_grouping():
    assert Decimal("118000") in numbers_in_text("Grand Total 1,18,000.00")


def test_indian_number_format():
    assert fmt_inr(Decimal("6200000")) == "62,00,000.00"
    assert fmt_inr(Decimal("70398.8")) == "70,398.80"


def test_gstin_check_digit():
    assert is_valid_gstin("29AABCA4521K1ZQ")
    assert not is_valid_gstin("29AABCA4521K1ZR")  # one character off -> fails check digit
    assert not is_valid_gstin("29AABCA4521K1Z")  # too short


def test_ifsc_format():
    assert is_valid_ifsc("HDFC0004521")
    assert not is_valid_ifsc("HDFC1004521")  # 5th character must be zero
