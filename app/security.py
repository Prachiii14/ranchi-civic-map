"""Visitor identity without storing IP addresses."""
from __future__ import annotations

import hashlib
import hmac
from typing import Mapping


def client_ip(headers: Mapping[str, str], peer: str | None) -> str:
    """Use the LAST X-Forwarded-For entry: the one added by the host's proxy.

    The first entries can be written by the visitor, so they cannot be trusted.
    """
    forwarded = headers.get("x-forwarded-for", "")
    parts = [p.strip() for p in forwarded.split(",") if p.strip()]
    return parts[-1] if parts else (peer or "unknown")


def visitor_hash(secret: str, ip: str) -> str:
    """Stable, non-reversible id used for one-vote-per-person and rate limits."""
    return hmac.new(secret.encode(), ip.encode(), hashlib.sha256).hexdigest()[:32]


def admin_ok(configured: str, supplied: str | None) -> bool:
    """Constant-time check. Admin is disabled when no token is configured."""
    if not configured or not supplied:
        return False
    return hmac.compare_digest(configured.encode(), supplied.encode())
