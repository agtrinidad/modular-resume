"""Keeps one running app per data folder, and lets a second start find the first.

Standard library only: `launch.py` uses it before the packages are known to be installed.

An operating system lock says whether a folder is in use. It ends with its process, so a crash
leaves nothing to clean up. The file beside it says where the app answers, and is believed only
when `/api/status` at that port returns the same random id.
"""

from __future__ import annotations

import hashlib
import http.client
import json
import os
import socket
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import IO, Any

DATA_DIR_VARIABLE = "MODULAR_RESUME_DATA_DIR"
DEFAULT_PORT = 8765
UNLOCKED_COPY = "An older copy of Modular Resume is already running."
CLOSE_IT = "Close its terminal window, then try again."
PACKAGE = Path(__file__).resolve().parent
ROOT = PACKAGE.parents[1]


@dataclass(frozen=True)
class Running:
    id: str
    port: int
    build: str
    launched: bool
    """Started by the launcher rather than from a terminal."""

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"


def default_data_dir() -> Path:
    chosen = os.environ.get(DATA_DIR_VARIABLE)
    return Path(chosen) if chosen else usual_data_dir()


def usual_data_dir() -> Path:
    if sys.platform == "win32":
        return _windows_local_app_data() / "modular-resume"
    import platformdirs

    return Path(platformdirs.user_data_dir("modular-resume", appauthor=False))


def _windows_local_app_data() -> Path:
    """The same folder platformdirs finds, without needing it installed."""
    if sys.platform != "win32":
        raise OSError("Only Windows has this folder")
    import ctypes

    found = ctypes.create_unicode_buffer(1024)
    local_app_data = 28
    if ctypes.windll.shell32.SHGetFolderPathW(None, local_app_data, None, 0, found) != 0:
        return Path(os.environ["LOCALAPPDATA"])
    return Path(found.value)


class Claim:
    """The right to run on a data folder, held until `release` or the end of the process."""

    def __init__(self, data_dir: Path, name: str = "running.lock") -> None:
        self.data_dir = data_dir
        self.name = name
        self._file: IO[bytes] | None = None

    def take(self) -> bool:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        file = (self.data_dir / self.name).open("a+b")
        try:
            file.seek(0)
            if sys.platform == "win32":
                import msvcrt

                msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            file.close()
            return False
        self._file = file
        return True

    def release(self) -> None:
        if self._file:
            self._file.close()
            self._file = None


def _record(data_dir: Path) -> Path:
    return data_dir / "running.json"


def write_record(data_dir: Path, running: Running) -> None:
    target = _record(data_dir)
    draft = target.with_suffix(".tmp")
    draft.write_text(json.dumps(asdict(running)), encoding="utf-8")
    draft.replace(target)


def read_record(data_dir: Path) -> Running | None:
    """What the last start wrote. It stays after the app stops, so the next start can reuse the port."""
    try:
        found = json.loads(_record(data_dir).read_text(encoding="utf-8"))
        running = Running(
            id=str(found["id"]),
            port=int(found["port"]),
            build=str(found["build"]),
            launched=bool(found["launched"]),
        )
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return running if running.id and 0 < running.port < 65536 else None


def find(data_dir: Path, timeout: float = 2) -> Running | None:
    """The app now running on this folder, confirmed by asking it."""
    running = read_record(data_dir)
    if running is None:
        return None
    if not _in_use(running.port):
        return None
    status = _ask(running.port, "GET", "/api/status", timeout)
    return running if isinstance(status, dict) and status.get("instance") == running.id else None


def unlocked_copy_runs(data_dir: Path, port: int = DEFAULT_PORT) -> bool:
    """Whether a copy from before the lock existed is probably using this folder.

    Such a copy cannot say which folder it uses, so only the usual folder and port are considered.
    """
    if data_dir.resolve() != usual_data_dir().resolve() or not _in_use(port):
        return False
    status = _ask(port, "GET", "/api/status", 2)
    return (
        isinstance(status, dict)
        and {"version", "renderer", "has_documents"} <= status.keys()
        and "instance" not in status
    )


def _in_use(port: int) -> bool:
    """Windows takes two seconds to report that nothing answers, and a bind says so at once."""
    with socket.socket() as probe:
        if sys.platform == "win32":
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind(("127.0.0.1", port))
        except OSError:
            return True
    return False


def wait_for(data_dir: Path, seconds: float) -> Running | None:
    end = time.monotonic() + seconds
    while True:
        if running := find(data_dir):
            return running
        if time.monotonic() >= end:
            return None
        time.sleep(0.1)


def ask_to_quit(running: Running) -> None:
    """The app finishes the requests it has, then stops."""
    _ask(running.port, "POST", "/api/quit", 5)


def wait_until_free(data_dir: Path, seconds: float) -> bool:
    end = time.monotonic() + seconds
    while True:
        claim = Claim(data_dir)
        if claim.take():
            claim.release()
            return True
        if time.monotonic() >= end:
            return False
        time.sleep(0.1)


def _ask(port: int, method: str, path: str, timeout: float) -> Any:
    # http.client ignores proxy settings, which must not apply to this computer's own address.
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        connection.request(method, path)
        # Another program may own the port now, so nothing about the answer is assumed.
        body = connection.getresponse().read(65536)
        return json.loads(body) if body else None
    except (OSError, ValueError, http.client.HTTPException):
        return None
    finally:
        connection.close()


def build_stamp() -> str:
    """Names this copy of the app by its content, so an update is noticed however it arrived."""
    digest = hashlib.sha256()
    places = [PACKAGE]
    if (ROOT / "uv.lock").is_file():
        web = ROOT / "frontend"
        places += [ROOT / "templates", ROOT / "uv.lock", ROOT / "pyproject.toml"]
        places += [web / "src", web / "public", web / "index.html", web / "package-lock.json"]
    for place in places:
        files = [place] if place.is_file() else sorted(place.rglob("*"))
        for file in files:
            inside = file.relative_to(place).parts
            if "__pycache__" in inside or (place == PACKAGE and inside[0].split(".")[0] == "web"):
                continue
            if file.is_file():
                digest.update(f"{place.name}/{'/'.join(inside)}\0".encode())
                digest.update(hashlib.sha256(file.read_bytes()).digest())
    return digest.hexdigest()[:16]
