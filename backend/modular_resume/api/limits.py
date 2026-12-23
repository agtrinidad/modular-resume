"""Stops oversized requests while they arrive, before they fill the disk."""

from __future__ import annotations

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

# Room for the form fields and boundaries that surround an uploaded file.
ENVELOPE_BYTES = 64 * 1024


class BodyLimit:
    def __init__(
        self,
        app: ASGIApp,
        *,
        limit: int,
        message: str,
        larger: dict[str, tuple[int, str]],
    ) -> None:
        self.app = app
        self.default = (limit, message)
        self.larger = larger

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        limit, message = self.larger.get(scope["path"], self.default)
        limit += ENVELOPE_BYTES
        refusal = JSONResponse({"detail": message}, 413)
        declared = Headers(scope=scope).get("content-length", "")
        if declared.isdecimal() and int(declared) > limit:
            await _discard(receive)
            await refusal(scope, receive, send)
            return

        seen = 0
        refused = started = False

        async def counted() -> Message:
            nonlocal seen, refused
            event = await receive()
            seen += len(event.get("body", b""))
            if seen <= limit:
                return event
            if not refused:
                refused = True
                if event.get("more_body"):
                    await _discard(receive)
            # Ends the read below without keeping what was sent.
            return {"type": "http.disconnect"}

        async def guarded(event: Message) -> None:
            nonlocal started
            if not refused:
                started = True
                await send(event)

        try:
            await self.app(scope, counted, guarded)
        except Exception:
            if not refused:
                raise
        if refused and not started:
            await refusal(scope, receive, send)


async def _discard(receive: Receive) -> None:
    """A browser reads no answer until it has sent everything, so the rest is thrown away."""
    while True:
        event = await receive()
        if event["type"] != "http.request" or not event.get("more_body"):
            return
