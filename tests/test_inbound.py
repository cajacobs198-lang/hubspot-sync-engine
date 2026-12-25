from datetime import datetime

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from hssync import worker
from hssync.models import AuditLog, Base, FieldClock, SourceCompany

DOMAIN = "example.com"
SOURCE_TIME = datetime(2026, 11, 2, 12)


@pytest.fixture
def sessions(monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine)
    monkeypatch.setattr(worker, "session_factory", lambda: factory)
    with factory.begin() as session:
        session.add(SourceCompany(domain=DOMAIN, properties={"lifecycle": "customer"},
                                  updated_at=SOURCE_TIME))
    return factory


def event(when, **props):
    return worker.apply_inbound_event({
        "properties": {"domain": DOMAIN, **props}, "occurredAt": when,
    })


@pytest.mark.parametrize("when", [
    "2026-11-01T12:00:00Z", "2026-11-02T07:00:00-05:00", None,
    "bad-date", "2026-11-04T00:00:00", True, 10**30,
])
def test_stale_tied_and_unverifiable_events_keep_source(sessions, when):
    decision, = event(when, lifecycle="lead")
    assert decision["chosen"] == "customer"
    with sessions() as session:
        row = session.get(SourceCompany, DOMAIN)
        assert row.properties == {"lifecycle": "customer"}
        assert row.updated_at == SOURCE_TIME
        assert session.query(AuditLog).one().chosen == "customer"


@pytest.mark.parametrize("reverse", [True, False])
def test_reordered_events_and_replay_converge(sessions, reverse):
    # Receipt time of a description edit must not make valid lifecycle events stale.
    event("2026-11-06T00:00:00Z", description="Warehouse team")
    events = [
        ("2026-11-03T00:00:00Z", "opportunity"),
        (1793750400000, "subscriber"),  # 2026-11-04 UTC
    ]
    for when, value in reversed(events) if reverse else events:
        event(when, lifecycle=value)
    event(events[0][0], lifecycle=events[0][1])
    with sessions() as session:
        row = session.get(SourceCompany, DOMAIN)
        assert row.properties == {"lifecycle": "subscriber", "description": "Warehouse team"}
        clock = session.get(FieldClock, (DOMAIN, "lifecycle"))
        assert clock.changed_at == datetime(2026, 11, 4)
        assert session.query(AuditLog).order_by(AuditLog.id.desc()).first().chosen == "subscriber"


def test_local_edit_after_webhook_supersedes_prior_clock(sessions):
    event("2026-11-03T00:00:00Z", lifecycle="opportunity")
    with sessions.begin() as session:
        row = session.get(SourceCompany, DOMAIN)
        row.properties = {"lifecycle": "customer"}
        row.updated_at = datetime(2026, 11, 5)
    decision, = event("2026-11-04T00:00:00Z", lifecycle="lead")
    assert decision["chosen"] == "customer"
