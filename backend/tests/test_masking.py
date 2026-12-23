"""Bank accounts leave the server masked (D-013), including inside the AI's raw extraction in stage output."""

from app.formatting import mask_account
from app.pipeline import _public_output


def test_mask_account_keeps_last_four():
    assert mask_account("018763004821") == "••••••••4821"
    assert mask_account("0187 6300 4821") == "••••••••4821"
    assert mask_account(None) is None
    assert mask_account("") is None


def test_raw_extraction_account_is_masked_in_stage_output():
    output = {"model": "m", "extraction": {"invoice_number": "INV-1", "bank_account_number": "018763004821"}}
    public = _public_output(output)
    assert public["extraction"]["bank_account_number"] == "••••••••4821"
    assert public["extraction"]["invoice_number"] == "INV-1"
    assert public["model"] == "m"
    # The stored output itself is untouched: re-checks after a review need the real number.
    assert output["extraction"]["bank_account_number"] == "018763004821"


def test_outputs_without_an_account_pass_through():
    for output in (None, {}, {"pages": 1}, {"extraction": None}, {"extraction": {"bank_account_number": None}}):
        assert _public_output(output) == output
