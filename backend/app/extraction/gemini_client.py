"""S2: the only place AI reads the invoice (D-019, D-027).

Reliability policy, learned from the Day 2 smoke test (one model returned 503s, another hung
for minutes):
  * every call has an explicit timeout;
  * the SDK's hidden internal retries are switched OFF;
  * we retry explicitly and visibly: primary model once -> fallback model once;
  * if both fail, we return no data and the pipeline fails closed to HOLD.
Every attempt is recorded so the run trail shows exactly what happened.
"""

import time
from dataclasses import dataclass, field
from functools import lru_cache

from google import genai
from google.genai import types
from pydantic import ValidationError

from ..config import get_settings
from ..policy import get_policy
from .schema import EXTRACTION_PROMPT, InvoiceExtraction


@dataclass
class Attempt:
    model: str
    ok: bool
    duration_ms: int
    error: str | None = None


@dataclass
class ExtractionResult:
    data: InvoiceExtraction | None
    model_used: str | None
    attempts: list[Attempt] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.data is not None


def _clean(value: str) -> str:
    return value.strip().strip("'\"")


@lru_cache
def _client(timeout_s: int) -> genai.Client:
    return genai.Client(
        api_key=_clean(get_settings().gemini_api_key),
        http_options=types.HttpOptions(
            timeout=timeout_s * 1000,  # milliseconds
            retry_options=types.HttpRetryOptions(attempts=1),  # no hidden retries
        ),
    )


def model_chain() -> list[str]:
    settings = get_settings()
    chain = [_clean(settings.gemini_model), _clean(settings.gemini_fallback_model)]
    return [m for i, m in enumerate(chain) if m and m not in chain[:i]]


def _describe_error(exc: Exception) -> str:
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    name = type(exc).__name__
    message = str(exc).split("\n")[0][:160]
    return f"{name} {code}: {message}" if code else f"{name}: {message}"


def extract_invoice(pdf_bytes: bytes) -> ExtractionResult:
    if not _clean(get_settings().gemini_api_key):
        return ExtractionResult(None, None, [Attempt("none", False, 0, "GEMINI_API_KEY not configured")])

    client = _client(get_policy().ai.extraction_timeout_s)
    attempts: list[Attempt] = []
    for model in model_chain():
        started = time.perf_counter()
        try:
            response = client.models.generate_content(
                model=model,
                contents=[
                    types.Part.from_bytes(data=pdf_bytes, mime_type="application/pdf"),
                    EXTRACTION_PROMPT,
                ],
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=InvoiceExtraction,
                    temperature=0,
                ),
            )
            parsed = response.parsed
            if not isinstance(parsed, InvoiceExtraction):
                parsed = InvoiceExtraction.model_validate_json(response.text or "")
            attempts.append(Attempt(model, True, _ms_since(started)))
            return ExtractionResult(parsed, model, attempts)
        except (ValidationError, ValueError) as exc:
            attempts.append(Attempt(model, False, _ms_since(started), f"Invalid output: {_describe_error(exc)}"))
        except Exception as exc:  # API errors, timeouts, network
            attempts.append(Attempt(model, False, _ms_since(started), _describe_error(exc)))
    return ExtractionResult(None, None, attempts)


def _ms_since(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)
