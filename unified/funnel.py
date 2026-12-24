"""Authenticated Shola demo behind the local Tailscale Funnel proxy."""
import argparse
from base64 import b64encode
from hmac import compare_digest
import os
from pathlib import Path
import re

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import PlainTextResponse


def protected_app(host, password):
    if not re.fullmatch(r"[a-z0-9-]+\.[a-z0-9-]+\.ts\.net", host):
        raise ValueError("Expected this device's Tailscale DNS name")
    if not re.fullmatch(r"[A-Za-z0-9_-]{24,128}", password):
        raise ValueError("Expected a generated URL-safe password")
    from unified.server import create_app

    app = create_app(allowed_hosts=(host,))
    credential = b64encode(f"judge:{password}".encode("ascii"))

    async def authenticate(scope, receive, send):
        if scope["type"] != "http":
            await app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        host_header = headers.get("host", "")
        forwarded_host = headers.get("x-forwarded-host", "")
        if host_header != host and not (
            host_header.startswith("127.0.0.1:") and forwarded_host == host
        ):
            await PlainTextResponse("Invalid host", status_code=400)(scope, receive, send)
            return
        scheme, _, token = headers.get("authorization", "").encode("latin1").partition(b" ")
        if scheme.lower() != b"basic" or not compare_digest(token, credential):
            await PlainTextResponse(
                "Sign in to the Shola Signal demo",
                status_code=401,
                headers={"WWW-Authenticate": 'Basic realm="Shola Signal", charset="UTF-8"',
                         "Cache-Control": "private, no-store"},
            )(scope, receive, send)
            return

        # The dedicated listener binds to IPv4 loopback and accepts this Funnel host.
        scope = dict(scope, scheme="https")
        scope["headers"] = [(name, value) for name, value in scope["headers"]
                            if name not in (b"host", b"authorization")]
        scope["headers"].append((b"host", host.encode("ascii")))

        async def no_cache(message):
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message)["Cache-Control"] = "private, no-store"
            await send(message)

        await app(scope, receive, no_cache)

    return authenticate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", required=True)
    parser.add_argument("--port", type=int, default=8893)
    parser.add_argument("--state", type=Path, required=True)
    args = parser.parse_args()
    state = args.state.resolve()
    password = (state / "password.txt").read_text(encoding="ascii").strip()
    os.environ["SHOLA_UNIFIED_HOME"] = str(state / "surveys")
    os.environ["SHOLA_DISCOVERY_HOME"] = str(state / "discovery")
    import uvicorn

    uvicorn.run(protected_app(args.host, password), host="127.0.0.1", port=args.port,
                proxy_headers=False, ws="none")


if __name__ == "__main__":
    main()
