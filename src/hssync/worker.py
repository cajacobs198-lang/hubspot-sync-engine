from datetime import datetime
import yaml
from pathlib import Path
from .models import session_factory, SourceCompany, DedupeState, AuditLog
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


def apply_inbound_event(event: dict) -> list[dict]:
    """Process a HubSpot webhook event; resolve field conflicts; write to source table."""
    spec = _load_object_spec("companies")
    domain = event["properties"].get("domain")
    if not domain:
        return []
    Session = session_factory()
    decisions: list[dict] = []
    with Session() as s:
        row = s.get(SourceCompany, domain)
        existing = row.properties if row else {}
        resolved_props = dict(existing)
        for field, value in event["properties"].items():
            policy = spec["fields"].get(field, {}).get("policy", "hubspot_wins")
            r = resolve(field, existing.get(field), value, policy)
            resolved_props[field] = r.chosen
            decisions.append(r.__dict__)
            s.add(AuditLog(
                object_key=f"companies:{domain}",
                field=field, policy=r.policy,
                chosen=str(r.chosen), overwrote=str(r.overwrote),
            ))
        if row:
            row.properties = resolved_props
            row.updated_at = datetime.utcnow()
        else:
            s.add(SourceCompany(domain=domain, properties=resolved_props, updated_at=datetime.utcnow()))
        s.commit()
    return decisions
