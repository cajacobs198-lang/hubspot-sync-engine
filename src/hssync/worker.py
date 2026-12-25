from datetime import datetime, timedelta, timezone
import yaml
from pathlib import Path
from .models import session_factory, SourceCompany, DedupeState, AuditLog, FieldClock
from .hubspot import HubSpotClient, payload_hash
from .conflict import resolve


def _load_object_spec(object_name: str) -> dict:
    return yaml.safe_load((Path("objects") / f"{object_name}.yaml").read_text())


def sync_companies_to_hubspot(hs_client: HubSpotClient | None = None, *, since: datetime | None = None) -> dict:
    """Sync changed companies at or after the optional UTC cutoff."""
    client = hs_client or HubSpotClient()
    Session = session_factory()
    sent, skipped = 0, 0
    with Session() as s:
        rows = s.query(SourceCompany)
        if since is not None:
            rows = rows.filter(SourceCompany.updated_at >= since)
        for row in rows:
            payload = {"properties": {**row.properties, "domain": row.domain}}
            h = payload_hash(payload)
            key = f"companies:{row.domain}"
            state = s.get(DedupeState, key)
            if state and state.last_hash == h:
                skipped += 1
                continue
            client.upsert_company(payload)
            if state:
                state.last_hash = h
                state.last_synced_at = datetime.utcnow()
            else:
                s.add(DedupeState(object_key=key, last_hash=h, last_synced_at=datetime.utcnow()))
            sent += 1
        s.commit()
    return {"sent": sent, "skipped_idempotent": skipped, "total": sent + skipped}


def _event_time(raw: object) -> datetime | None:
    """Read epoch milliseconds or ISO 8601 with an offset into the DB's naive UTC."""
    try:
        if type(raw) is int:
            return datetime(1970, 1, 1) + timedelta(milliseconds=raw)
        if isinstance(raw, str):
            parsed = datetime.fromisoformat(raw)
            if parsed.tzinfo is not None:
                return parsed.astimezone(timezone.utc).replace(tzinfo=None)
    except (ValueError, OverflowError):
        pass
    return None


def apply_inbound_event(event: dict) -> list[dict]:
    """Apply a normalized company event, keeping arrival and event times separate."""
    spec = _load_object_spec("companies")
    domain = event["properties"].get("domain")
    if not domain:
        return []
    incoming = _event_time(event.get("occurredAt"))
    Session = session_factory()
    decisions: list[dict] = []
    with Session() as s:
        row = s.get(SourceCompany, domain, with_for_update=True)
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        existing = row.properties if row else {}
        resolved_props = dict(existing)
        clocks = {}
        for field, config in spec["fields"].items():
            if config["policy"] != "most_recent":
                continue
            clock = s.get(FieldClock, (domain, field))
            if clock is None:
                clock = FieldClock(domain=domain, field=field)
                s.add(clock)
            # Anchor local edits before an unrelated inbound property changes updated_at.
            if row is None or clock.changed_at is None or clock.value != existing.get(field):
                clock.changed_at = row.updated_at if row else now
                clock.value = existing.get(field)
            clocks[field] = clock

        for field, value in event["properties"].items():
            if field == spec["primary_key"]:
                continue
            policy = spec["fields"].get(field, {}).get("policy", "hubspot_wins")
            clock = clocks.get(field)
            source_ts = clock.changed_at if clock else None
            r = resolve(field, existing.get(field), value, policy,
                        source_ts=source_ts, hubspot_ts=incoming)
            if clock and (existing.get(field) is None or (incoming and incoming > source_ts)):
                clock.value = r.chosen
                clock.changed_at = incoming or now
            resolved_props[field] = r.chosen
            decisions.append(r.__dict__)
            s.add(AuditLog(
                object_key=f"companies:{domain}",
                field=field, policy=r.policy,
                chosen=str(r.chosen), overwrote=str(r.overwrote),
            ))
        if row is None:
            s.add(SourceCompany(domain=domain, properties=resolved_props, updated_at=now))
        elif existing != resolved_props:
            row.properties = resolved_props
            row.updated_at = now
        s.commit()
    return decisions
