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


def test_cutoff_is_inclusive_and_does_not_mark_older_rows_sent():
    _seed()
    cutoff = datetime(2025, 1, 1)
    with session_factory()() as s:
        s.get(SourceCompany, "stripe.com").updated_at = cutoff
        s.add(SourceCompany(domain="older.example", properties={}, updated_at=datetime(2024, 12, 31)))
        s.commit()
    assert sync_companies_to_hubspot(since=cutoff) == {"sent": 1, "skipped_idempotent": 0, "total": 1}
    assert sync_companies_to_hubspot() == {"sent": 1, "skipped_idempotent": 1, "total": 2}


def test_cli_filters_before_sending():
    from click.testing import CliRunner
    from datetime import timedelta
    from hssync.cli import cli

    _seed()
    with session_factory()() as s:
        s.add(SourceCompany(domain="older.example", properties={}, updated_at=datetime.utcnow() - timedelta(hours=2)))
        s.commit()
    args = ["sync", "--object", "companies"]
    runner = CliRunner()
    for invalid in ("0h", "1", "-2d", "999999999d"):
        assert runner.invoke(cli, args + ["--since", invalid]).exit_code == 2
    recent = runner.invoke(cli, args + ["--since", "1h"])
    assert recent.exit_code == 0 and "'total': 1" in recent.output
    default = runner.invoke(cli, args)
    assert default.exit_code == 0 and "'total': 2" in default.output
