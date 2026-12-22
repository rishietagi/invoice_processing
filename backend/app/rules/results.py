"""Result types shared by every rule and stage."""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any, Literal

Outcome = Literal["pass", "info", "hold", "reject", "skipped"]
BLOCKING: tuple[Outcome, ...] = ("hold", "reject")


def jsonable(value: Any) -> Any:
    """Make evidence safe for JSONB: Decimal -> str (exact), date -> ISO string."""
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(v) for v in value]
    return value


@dataclass
class RuleResult:
    code: str  # e.g. TOL-PRICE
    stage: str  # e.g. S7
    outcome: Outcome
    message: str  # finance-readable, with the actual numbers
    evidence: dict[str, Any] = field(default_factory=dict)
    action: str | None = None  # recommended next step if this rule stops the invoice

    def __post_init__(self) -> None:
        self.evidence = jsonable(self.evidence)

    @property
    def blocking(self) -> bool:
        return self.outcome in BLOCKING


@dataclass
class StageReport:
    stage: str
    name: str
    rules: list[RuleResult] = field(default_factory=list)
    summary: str = ""
    output: dict[str, Any] = field(default_factory=dict)
    skipped_reason: str | None = None

    def __post_init__(self) -> None:
        self.output = jsonable(self.output)

    @property
    def status(self) -> str:
        if self.skipped_reason:
            return "skipped"
        if any(r.blocking for r in self.rules):
            return "flagged"
        return "passed"

    @property
    def has_positive_evidence(self) -> bool:
        return any(r.outcome == "pass" for r in self.rules)
