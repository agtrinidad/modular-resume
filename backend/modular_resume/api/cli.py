"""Starts the local server and opens the browser."""

from __future__ import annotations

import argparse
import socket
import threading
import webbrowser
from pathlib import Path

import platformdirs
import uvicorn

from ..registry import discover
from .app import create_app
from .services import Services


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


def free_port(preferred: int) -> int:
    for port in (preferred, 0):
        with socket.socket() as probe:
            try:
                probe.bind(("127.0.0.1", port))
            except OSError:
                continue
            return int(probe.getsockname()[1])
    raise SystemExit("No free port was found")


def main() -> None:
    parser = argparse.ArgumentParser(prog="modular-resume", description="Local resume workshop")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true", help="Do not open a browser window")
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=Path(platformdirs.user_data_dir("modular-resume", appauthor=False)),
        help="Where your library is stored",
    )
    args = parser.parse_args()
    port = free_port(args.port)
    url = f"http://127.0.0.1:{port}"
    found = build_services(args.data_dir)
    web = Path(__file__).resolve().parents[1] / "web"
    print(f"Modular Resume is running at {url}\nYour data: {args.data_dir}\nPress Ctrl+C to stop.")
    if not (web / "index.html").is_file():
        print("The interface is not built. Run: npm --prefix frontend run build")
    elif not args.no_browser:
        threading.Timer(0.8, webbrowser.open, (url,)).start()
    try:
        uvicorn.run(create_app(found, web), host="127.0.0.1", port=port, log_level="warning")
    finally:
        found.store.close()


if __name__ == "__main__":
    main()
