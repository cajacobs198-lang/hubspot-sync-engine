import os
os.environ["USE_MOCK_HUBSPOT"] = "true"
os.environ["DATABASE_URL"] = "sqlite:///./test_idem.db"

from datetime import datetime
from hssync.models import session_factory, SourceCompany, DedupeState
from hssync.worker import sync_companies_to_hubspot


def _seed():
    Session = session_factory()
    with Session() as s:
        for r in s.query(SourceCompany).all():
            s.delete(r)
        for r in s.query(DedupeState).all():
            s.delete(r)
        s.add(SourceCompany(
            domain="stripe.com",
            properties={"name": "Stripe", "industry": "Payments", "arr": 14_400_000_000},
            updated_at=datetime.utcnow(),
        ))
        s.commit()


def test_first_sync_sends_then_skips_when_unchanged():
    _seed()
    first = sync_companies_to_hubspot()
    assert first["sent"] == 1
    second = sync_companies_to_hubspot()
    assert second["sent"] == 0
    assert second["skipped_idempotent"] == 1


def test_resync_after_change_sends_again():
    _seed()
    sync_companies_to_hubspot()
    Session = session_factory()
    with Session() as s:
        row = s.get(SourceCompany, "stripe.com")
        row.properties = {**row.properties, "arr": 16_000_000_000}
        s.commit()
    out = sync_companies_to_hubspot()
    assert out["sent"] == 1
