"""Loads and validates the AP policy thresholds from policy.toml (D-029)."""

import tomllib
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, Field, PositiveInt

POLICY_FILE = Path(__file__).with_name("policy.toml")


class CompanyPolicy(BaseModel):
    name: str
    gstin: str

    @property
    def state_code(self) -> str:
        return self.gstin[:2]


class TolerancePolicy(BaseModel):
    price_pct: Decimal = Field(ge=0, le=100)
    price_abs: Decimal = Field(ge=0)
    under_billing_info_pct: Decimal = Field(ge=0, le=100)
    arithmetic_abs: Decimal = Field(ge=0)


class DuplicatePolicy(BaseModel):
    window_days: PositiveInt
    total_abs: Decimal = Field(ge=0)


class ExtractionPolicy(BaseModel):
    scanned_min_chars: PositiveInt
    description_match_min: int = Field(ge=0, le=100)


class TaxPolicy(BaseModel):
    currency: str
    valid_gst_rates: list[Decimal]


class LimitsPolicy(BaseModel):
    max_upload_mb: PositiveInt

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


class AiPolicy(BaseModel):
    extraction_timeout_s: PositiveInt
    explanation_timeout_s: PositiveInt


class Policy(BaseModel):
    company: CompanyPolicy
    tolerance: TolerancePolicy
    duplicates: DuplicatePolicy
    extraction: ExtractionPolicy
    tax: TaxPolicy
    limits: LimitsPolicy
    ai: AiPolicy


@lru_cache
def get_policy() -> Policy:
    with open(POLICY_FILE, "rb") as handle:
        return Policy.model_validate(tomllib.load(handle))
