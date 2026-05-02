import os
import hashlib
import hmac
import httpx
from tenacity import retry, stop_after_attempt, wait_exponential
from .config import settings

BASE = "https://api.hubapi.com"


class HubSpotClient:
    def __init__(self):
        self.token = settings().hubspot_private_app_token

    @retry(stop=stop_after_attempt(5), wait=wait_exponential(min=1, max=30))
    def upsert_company(self, payload: dict) -> dict:
        if settings().use_mock_hubspot:
            return {"id": "mock-" + payload.get("properties", {}).get("domain", "x"), "properties": payload["properties"]}
        with httpx.Client(timeout=10.0) as c:
            r = c.post(
                f"{BASE}/crm/v3/objects/companies",
                json=payload,
                headers={"Authorization": f"Bearer {self.token}"},
            )
            if r.status_code == 409:
                r = c.patch(
                    f"{BASE}/crm/v3/objects/companies/{payload['properties']['domain']}?idProperty=domain",
                    json={"properties": payload["properties"]},
                    headers={"Authorization": f"Bearer {self.token}"},
                )
            r.raise_for_status()
            return r.json()


def verify_webhook_signature(secret: str, request_body: bytes, signature_header: str) -> bool:
    """Constant-time comparison of HMAC-SHA256 of raw body."""
    expected = hmac.new(secret.encode(), request_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_header or "")


def payload_hash(payload: dict) -> str:
    """Stable hash for idempotency; sorted keys so order doesn't matter."""
    import json
    blob = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256(blob.encode()).hexdigest()
