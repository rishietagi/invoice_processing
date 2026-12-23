"""Human-readable formatting used in rule messages and test data."""

from decimal import ROUND_HALF_UP, Decimal

TWO = Decimal("0.01")


def fmt_inr(value: Decimal) -> str:
    """Indian digit grouping: 118000 -> '1,18,000.00'."""
    value = Decimal(value).quantize(TWO, ROUND_HALF_UP)
    sign = "-" if value < 0 else ""
    whole, frac = f"{abs(value):.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups) + "," + tail
    return f"{sign}{whole}.{frac}"


def rupees(value: Decimal) -> str:
    return f"₹{fmt_inr(value)}"


def qty(value: Decimal) -> str:
    """200.000 -> '200', 12.5 -> '12.5'."""
    text = f"{Decimal(value).normalize():f}"
    return text


def mask_account(account: str | None) -> str | None:
    """Show only the last 4 digits of a bank account (D-013)."""
    if not account:
        return None
    digits = account.replace(" ", "")
    return "•" * max(len(digits) - 4, 0) + digits[-4:]
