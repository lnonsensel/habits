import os
from fastapi import Request

# Comma-separated list of trusted reverse-proxy IPs, e.g. "172.20.0.5,10.0.0.1".
# Only requests whose TCP peer matches an entry here will have X-Real-IP /
# X-Forwarded-For headers trusted for rate-limiting and audit purposes.
# Leave unset (default) to always use the direct TCP peer address.
_TRUSTED_PROXIES = frozenset(
    ip.strip() for ip in os.getenv("TRUSTED_PROXY_IPS", "").split(",") if ip.strip()
)


def get_client_ip(request: Request) -> str:
    """Return the real client IP.

    Trusts X-Real-IP / X-Forwarded-For only when the direct TCP peer is in
    TRUSTED_PROXY_IPS.  Prevents header-spoofing by untrusted callers who hit
    the backend directly (e.g. via the exposed :3000 port).
    """
    peer = request.client.host if request.client else None
    if _TRUSTED_PROXIES and peer in _TRUSTED_PROXIES:
        ip = (
            request.headers.get("X-Real-IP")
            or request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
        )
        if ip:
            return ip
    return peer or "unknown"
