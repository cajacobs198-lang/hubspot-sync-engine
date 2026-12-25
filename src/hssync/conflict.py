from dataclasses import dataclass
from datetime import datetime
from typing import Any


@dataclass
class Resolution:
    field: str
    chosen: Any
    policy: str
    overwrote: Any | None


def _append(a, b):
    if isinstance(a, list) and isinstance(b, list):
        seen, out = set(), []
        for v in a + b:
            if v not in seen:
                seen.add(v)
                out.append(v)
        return out
    if isinstance(a, str) and isinstance(b, str):
        if b in a:
            return a
        if a in b:
            return b
        return f"{a}\n{b}".strip()
    return b if a is None else a


def resolve(
    field: str,
    source_value: Any,
    hubspot_value: Any,
    policy: str,
    source_ts: datetime | None = None,
    hubspot_ts: datetime | None = None,
) -> Resolution:
    if policy == "source_wins":
        return Resolution(field, source_value, policy, hubspot_value)
    if policy == "hubspot_wins":
        return Resolution(field, hubspot_value, policy, source_value)
    if policy == "most_recent":
        # A tie or missing timestamp is insufficient evidence to displace a known value.
        newer = source_ts is not None and hubspot_ts is not None and hubspot_ts > source_ts
        if source_value is None or newer:
            return Resolution(field, hubspot_value, policy, source_value)
        return Resolution(field, source_value, policy, hubspot_value)
    if policy == "append":
        return Resolution(field, _append(hubspot_value, source_value), policy, None)
    raise ValueError(f"unknown policy {policy!r}")
