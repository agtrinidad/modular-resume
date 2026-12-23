"""Knows whether anyone is using the app, and stops it on request or when it is left alone."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from starlette.responses import Response
from starlette.types import ASGIApp, Receive, Scope, Send

from ..schema import new_id

PRESENCE_PATH = "/api/presence"
# A longer gap between two ticks means the computer slept, and sleep is not idle time.
LONGEST_TICK = 1.0


class Lifecycle:
    """`tick` runs often on the event loop, the only thread that touches this object."""

    def __init__(
        self,
        *,
        build: str = "",
        idle_seconds: float | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.instance = new_id()
        self.build = build
        self.idle_seconds = idle_seconds
        self.tabs = 0
        self.requests = 0
        self.stopping = False
        self._closing = asyncio.Event()
        self._idle = 0.0
        self._clock = clock
        self._last = clock()

    def tick(self) -> bool:
        """True when it is time to stop."""
        now = self._clock()
        passed, self._last = min(now - self._last, LONGEST_TICK), now
        if self.tabs or self.requests:
            self._idle = 0.0
        else:
            self._idle += passed
        if self.idle_seconds is not None and self._idle >= self.idle_seconds:
            self.stopping = True
        return self.stopping

    def used(self) -> None:
        self._idle = 0.0

    def close_tabs(self) -> None:
        """Ends the open tab connections, which would otherwise hold up the server's shutdown."""
        self._closing.set()

    async def hold(self, receive: Receive) -> None:
        """Counts a tab until it disconnects or the app stops."""
        self.tabs += 1
        gone = asyncio.create_task(_disconnected(receive))
        closing = asyncio.create_task(self._closing.wait())
        try:
            await asyncio.wait({gone, closing}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            gone.cancel()
            closing.cancel()
            self.tabs -= 1
            self.used()


async def _disconnected(receive: Receive) -> None:
    while (await receive())["type"] != "http.disconnect":
        pass


class CountRequests:
    """Every request but a tab's open connection counts as use, for as long as it runs."""

    def __init__(self, app: ASGIApp, lifecycle: Lifecycle) -> None:
        self.app = app
        self.lifecycle = lifecycle

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"] == PRESENCE_PATH:
            await self.app(scope, receive, send)
            return
        self.lifecycle.requests += 1
        try:
            await self.app(scope, receive, send)
        finally:
            self.lifecycle.requests -= 1
            self.lifecycle.used()


class HeldOpen(Response):
    """Sends its headers and then nothing. The browser closes it with the tab, however the tab ends."""

    def __init__(self, lifecycle: Lifecycle) -> None:
        super().__init__(
            media_type="text/plain",
            headers={"Cache-Control": "no-store", "X-App-Build": lifecycle.build},
        )
        del self.headers["content-length"]
        self.lifecycle = lifecycle

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        await send({"type": "http.response.start", "status": 200, "headers": self.raw_headers})
        # Some browsers hand over the response only after its first byte.
        await send({"type": "http.response.body", "body": b"\n", "more_body": True})
        await self.lifecycle.hold(receive)
        await send({"type": "http.response.body", "body": b"", "more_body": False})


def lifecycle_of(request: Request) -> Lifecycle:
    found = request.app.state.lifecycle
    assert isinstance(found, Lifecycle)  # noqa: S101
    return found


L = Annotated[Lifecycle, Depends(lifecycle_of)]
router = APIRouter(prefix="/api")


# POST, because browsers always name the calling website on a POST, so other sites are refused.
@router.post("/presence", include_in_schema=False)
async def presence(lifecycle: L) -> Response:
    return HeldOpen(lifecycle)


@router.post("/quit", status_code=204)
async def quit_app(lifecycle: L) -> None:
    """Requests under way are finished first."""
    lifecycle.stopping = True
