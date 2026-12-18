from datetime import datetime, timedelta
from hssync.conflict import resolve


def test_source_wins():
    r = resolve("name", "Stripe", "Stripe Inc", "source_wins")
    assert r.chosen == "Stripe"
    assert r.overwrote == "Stripe Inc"


def test_hubspot_wins():
    r = resolve("description", "db copy", "editor copy", "hubspot_wins")
    assert r.chosen == "editor copy"


def test_most_recent_picks_newer_side():
    now = datetime.utcnow()
    r = resolve("lifecycle", "customer", "opportunity", "most_recent",
                source_ts=now, hubspot_ts=now - timedelta(hours=1))
    assert r.chosen == "customer"


def test_append_lists_dedupes():
    r = resolve("notes", ["a", "b"], ["b", "c"], "append")
    assert r.chosen == ["b", "c", "a"]


def test_append_strings_avoids_duplication():
    r = resolve("notes", "hello\nworld", "hello", "append")
    # hubspot's 'hello' is already inside the source value, so keep the source value as is
    assert r.chosen == "hello\nworld"
