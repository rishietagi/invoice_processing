"""Deterministic rules engine (S3-S8). No AI in this package.

Every rule returns a RuleResult: rule code, outcome, a finance-readable message, and the
evidence (expected / actual / threshold) it used. The verdict is computed from these alone.
"""
