"""D-028: two copies of the same invoice processed at the same moment -> exactly ONE approval.

Real Postgres (Neon) is required, because the protection lives in the database: row locks on PO
lines (SELECT ... FOR UPDATE), a re-check of the balance under the lock, and the partial
unique index on approved invoices. Runs in a throwaway schema, so real data is untouched.

Opt-in (slow from outside the DB's region):   RUN_DB_TESTS=1 pytest tests/test_concurrency.py
"""

import os
import threading
import uuid

import pytest
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import sessionmaker

from app.config import get_settings
from app.models import Invoice, LedgerEntry, Run
from scripts.invoice_pdf import render_invoice
from scripts.make_samples import SAMPLES

from .conftest import HAPPY_FILE, happy_extraction

pytestmark = pytest.mark.skipif(os.environ.get("RUN_DB_TESTS") != "1", reason="set RUN_DB_TESTS=1 to run DB tests")


@pytest.fixture(scope="module")
def test_db(monkeypatch_module):
    settings = get_settings()
    schema = f"test_{uuid.uuid4().hex[:8]}"
    # The pooled (PgBouncer) endpoint ignores per-connection search_path, so use the direct endpoint.
    url = settings.sqlalchemy_url.replace("-pooler.", ".")
    admin = create_engine(url, connect_args={"prepare_threshold": None})
    with admin.begin() as conn:
        conn.exec_driver_sql(f"CREATE SCHEMA {schema}")
    engine = create_engine(url, connect_args={"prepare_threshold": None, "options": f"-csearch_path={schema}"},
                           pool_size=5, max_overflow=5)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    import app.pipeline as pipeline
    import scripts.setup_db as setup_db
    monkeypatch_module.setattr(setup_db, "get_engine", lambda: engine)
    monkeypatch_module.setattr(setup_db, "new_session", factory)
    monkeypatch_module.setattr(pipeline, "new_session", factory)
    # S9 must not call the AI in tests: force the deterministic template.
    from app.explain import Explanation, template_explanation
    monkeypatch_module.setattr(pipeline, "explain", lambda facts, prefer_model=None: Explanation(
        template_explanation(facts), "template", []))

    setup_db.create_schema(reset=False)
    setup_db.seed_master_data()
    yield factory
    engine.dispose()
    with admin.begin() as conn:
        conn.exec_driver_sql(f"DROP SCHEMA {schema} CASCADE")
    admin.dispose()


@pytest.fixture(scope="module")
def monkeypatch_module():
    mp = pytest.MonkeyPatch()
    yield mp
    mp.undo()


def make_run(factory, pdf: bytes) -> int:
    """A run whose AI extraction is already saved, so S2 reuses it (no AI call)."""
    import hashlib
    with factory() as session:
        run = Run(file_name="race.pdf", file_hash=hashlib.sha256(pdf).hexdigest(), file_bytes=pdf, file_size=len(pdf),
                  model_used="test-fixture")
        session.add(run)
        session.flush()
        session.add(Invoice(run_id=run.id, extraction={"data": happy_extraction().model_dump(), "attempts": []}))
        session.commit()
        return run.id


def test_two_simultaneous_copies_only_one_is_approved(test_db):
    from app.pipeline import stream_run

    pdf = render_invoice(SAMPLES[HAPPY_FILE])
    run_a = make_run(test_db, pdf)
    run_b = make_run(test_db, pdf + b"\n% second copy forwarded by the buyer\n")  # different bytes, same invoice

    barrier = threading.Barrier(2)
    errors: list[BaseException] = []

    def go(run_id: int) -> None:
        try:
            barrier.wait()
            for _ in stream_run(run_id):
                pass
        except BaseException as exc:  # surface thread errors in the test
            errors.append(exc)

    threads = [threading.Thread(target=go, args=(r,)) for r in (run_a, run_b)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=300)
    assert not errors, errors

    with test_db() as session:
        verdicts = dict(session.execute(select(Run.id, Run.system_verdict).where(Run.id.in_((run_a, run_b)))).all())
        approvals = [rid for rid, v in verdicts.items() if v == "approve"]
        postings = session.scalar(select(func.count()).select_from(LedgerEntry))
        approved_invoices = session.scalar(select(func.count()).select_from(Invoice).where(Invoice.is_approved))
        losing_rules = session.execute(text(
            "SELECT rule_code FROM rule_results WHERE run_id = :r AND outcome IN ('hold','reject')"),
            {"r": next(r for r in verdicts if r not in approvals)}).scalars().all()

    assert len(approvals) == 1, verdicts  # never paid twice
    assert approved_invoices == 1
    assert postings == 3  # the 3 PO lines drawn down exactly once
    # The loser was stopped by whichever guard it reached first:
    # S5 duplicate check, the balance re-check under lock, or the DB unique index.
    assert set(losing_rules) & {"DUP-EXACT", "LEDGER-CHANGED", "DUP-RACE", "LEDGER-OVERRUN"}, losing_rules
    print(f"\nverdicts={verdicts}; loser stopped by {sorted(set(losing_rules))}")
