from fastapi import FastAPI, Request, HTTPException, Header
from .config import settings
from .hubspot import verify_webhook_signature
from .worker import sync_companies_to_hubspot, apply_inbound_event

app = FastAPI(title="HubSpot Sync Engine", version="0.1.0")


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/admin/sync/companies")
def admin_sync():
    return sync_companies_to_hubspot()


@app.post("/hooks/hubspot")
async def hubspot_webhook(req: Request, x_hubspot_signature: str = Header(default="")):
    body = await req.body()
    if not verify_webhook_signature(settings().hubspot_webhook_secret, body, x_hubspot_signature):
        raise HTTPException(401, "bad signature")
    payload = await req.json()
    decisions = []
    for event in payload if isinstance(payload, list) else [payload]:
        decisions.extend(apply_inbound_event(event))
    return {"applied": len(decisions)}
