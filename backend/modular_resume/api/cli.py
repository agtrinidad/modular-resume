"""Starts the local server and opens the browser."""

from __future__ import annotations

import argparse
import contextlib
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path

import uvicorn
from uvicorn.config import LOGGING_CONFIG

from ..instance import (
    CLOSE_IT,
    DEFAULT_PORT,
    PACKAGE,
    UNLOCKED_COPY,
    Claim,
    Running,
    build_stamp,
    default_data_dir,
    read_record,
    unlocked_copy_runs,
    wait_for,
    write_record,
)
from ..registry import discover
from .app import create_app
from .lifecycle import Lifecycle
from .services import Services

WEB = PACKAGE / "web"


def build_services(data_dir: Path) -> Services:
    from ..render.typst_renderer import TypstRenderer
    from ..storage.sqlite_store import SqliteStore

    data_dir.mkdir(parents=True, exist_ok=True)
    return Services(
        store=SqliteStore(data_dir / "library.sqlite3"),
        renderer=TypstRenderer(),
        importers=discover("modular_resume.importers"),
        exporters={e.format: e for e in discover("modular_resume.exporters")},
    )


def _bind(port: int) -> socket.socket:
    listener = socket.socket()
    try:
        if sys.platform == "win32":
            # Windows would otherwise let two programs share one port.
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind(("127.0.0.1", port))
    except OSError:
        listener.close()
        raise
    return listener


def open_listener(preferred: int, patience: float = 0.3) -> socket.socket:
    """Binds the preferred port, or any free one. The port is held from here on.

    The patience also outlasts another start, which binds a port for an instant to see if it is used.
    """
    end = time.monotonic() + patience
    while True:
        try:
            return _bind(preferred)
        except OSError:
            if time.monotonic() >= end:
                break
        time.sleep(0.1)
    try:
        return _bind(0)
    except OSError:
        raise SystemExit("No free port was found") from None


class Server(uvicorn.Server):
    def __init__(self, config: uvicorn.Config, lifecycle: Lifecycle) -> None:
        super().__init__(config)
        self.lifecycle = lifecycle

    async def on_tick(self, counter: int) -> bool:
        stop = self.lifecycle.tick()
        return await super().on_tick(counter) or stop

    async def shutdown(self, sockets: list[socket.socket] | None = None) -> None:
        self.lifecycle.close_tabs()
        await super().shutdown(sockets)


def serve(
    claim: Claim,
    listener: socket.socket,
    *,
    launched: bool = False,
    idle_seconds: float | None = None,
) -> None:
    """Runs until told to stop. The claim must have been taken."""
    lifecycle = Lifecycle(build=build_stamp(), idle_seconds=idle_seconds)
    found = build_services(claim.data_dir)
    try:
        app = create_app(found, WEB, lifecycle)
        # The launcher has set up its own log file.
        config = uvicorn.Config(
            app,
            log_level="warning",
            access_log=False,
            log_config=None if launched else LOGGING_CONFIG,
        )
        port = int(listener.getsockname()[1])
        write_record(claim.data_dir, Running(lifecycle.instance, port, lifecycle.build, launched))
        with contextlib.suppress(KeyboardInterrupt):
            Server(config, lifecycle).run(sockets=[listener])
    finally:
        listener.close()
        found.store.close()


def main() -> None:
    parser = argparse.ArgumentParser(prog="modular-resume", description="Local resume workshop")
    parser.add_argument("--port", type=int, help=f"Preferred port (default: {DEFAULT_PORT})")
    parser.add_argument("--no-browser", action="store_true", help="Do not open a browser window")
    parser.add_argument(
        "--data-dir", type=Path, default=default_data_dir(), help="Where your library is stored"
    )
    args = parser.parse_args()
    has_interface = (WEB / "index.html").is_file()
    claim = Claim(args.data_dir)
    if not claim.take():
        running = wait_for(args.data_dir, 20)
        if running is None:
            raise SystemExit(
                f"Another copy of Modular Resume is using {args.data_dir} but does not answer. "
                "Close it, then try again."
            )
        print(f"Modular Resume is already running at {running.url}\nYour data: {args.data_dir}")
        if not args.no_browser:
            webbrowser.open(running.url)
        return
    try:
        if unlocked_copy_runs(args.data_dir):
            raise SystemExit(f"{UNLOCKED_COPY} {CLOSE_IT}")
        listener = open_listener(last_port(args.data_dir) if args.port is None else args.port)
        url = f"http://127.0.0.1:{listener.getsockname()[1]}"
        print(
            f"Modular Resume is running at {url}\nYour data: {args.data_dir}\nPress Ctrl+C to stop."
        )
        if not has_interface:
            print("The interface is not built. Run: npm --prefix frontend run build")
        elif not args.no_browser:
            threading.Timer(0.8, webbrowser.open, (url,)).start()
        serve(claim, listener)
    finally:
        claim.release()


def last_port(data_dir: Path) -> int:
    """Open tabs can only reconnect to the address they came from."""
    last = read_record(data_dir)
    return last.port if last else DEFAULT_PORT


if __name__ == "__main__":
    main()
