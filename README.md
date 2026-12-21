# hubspot-sync-engine

This company sync prototype uses a mock HubSpot client by default. It filters changes by timestamp, suppresses repeat writes and logs how it resolves inbound field conflicts. See [integration limits](#known-limitations) before connecting a portal.

## The GTM problem this solves

A rep can edit an account while a warehouse sync is running. Each field has a conflict policy so the worker can choose a value and record what it replaced.

## Architecture

```mermaid
flowchart LR
    A[(Postgres<br/>source of truth)] -->|periodic delta| B[Sync worker]
    B -->|upsert per company| C[HubSpot CRM API]
    C -->|webhook event| D[/POST /hooks/hubspot/]
    D -->|conflict resolution| A
    D --> F[Audit log]
```

## Quick start

```bash
cp .env.example .env  # keep USE_MOCK_HUBSPOT=true
docker compose up --build -d

# Run a one-shot sync of accounts:
docker compose exec api python -m hssync.cli sync --object companies --since 1h
```

The CLI selects rows updated at or after the UTC cutoff. Use positive whole minutes, hours or days, such as `30m`, `1h` or `7d`. The default is `24h`. An empty database returns zero rows. The [sync tests](tests/test_idempotency.py) seed local records and exercise the inclusive boundary, repeated runs and invalid windows. Calling the Python worker without a cutoff scans all rows.

## Conflict resolution

For every field on every object you sync, you declare a policy:

```yaml
# objects/companies.yaml
object: companies
primary_key: domain
fields:
  name:        { policy: source_wins }
  industry:    { policy: source_wins }
  arr:         { policy: source_wins }
  description: { policy: hubspot_wins }   # editorial, owned by marketing
  lifecycle:   { policy: most_recent }    # whichever side wrote last
  notes:       { policy: append }         # union of both, deduped
```

The four policies (`source_wins`, `hubspot_wins`, `most_recent`, `append`) cover every real-world case I've encountered. The audit log records which policy fired and what was overwritten so RevOps can reverse-engineer surprises.

## Idempotency

Every outbound write includes a `dedupe_hash` derived from `(object_id, payload_hash)`. The worker stores the last hash it sent per object; if the next batch produces the same hash, the call is skipped. This makes "run it again, it's safe" actually true.

## Layout

```
src/hssync/
  api.py          FastAPI: webhook receiver + admin endpoints
  worker.py       APScheduler-driven outbound + inbound sync
  hubspot.py      HubSpot client wrapper (rate-limit aware)
  conflict.py     Field-policy resolver
  models.py       SQLAlchemy: source rows + audit + dedupe state
  config.py
objects/          YAML field-policy definitions
tests/
```

## Known limitations

Tested against the mock client only. Before pointing a real HubSpot portal at it:

- **Upsert by domain.** The client creates a company and falls back to `PATCH ...?idProperty=domain` on a 409. HubSpot only accepts unique-value properties as `idProperty`, and creating a duplicate company doesn't return a 409. A search-then-update flow (or a custom unique property) is needed.
- **Webhook signature.** The check is HMAC-SHA256 over the raw body. HubSpot's v3 signature also covers the method, URI and timestamp, and is base64-encoded in `X-HubSpot-Signature-v3`.
- **Inbound events are applied inside the request.** There is no durable queue yet, so an event that fails mid-request is lost unless HubSpot retries it.

MIT.
