"""Brings the app up to date, starts it and opens the browser, for `Modular Resume.exe`.

Standard library only until the server starts, because the packages may be missing or old.

It reports to the program through stdout, one line each, fields separated by tabs:
    status  <text>                               what is happening now
    setup   <text>                               run `uv sync` with this text shown, then start me again
    repair  <text>                               the same, reinstalling every package
    error   <what happened> <what to do> <log> <web page or nothing>
    done
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import webbrowser
from importlib import metadata
from pathlib import Path

from .instance import (
    PACKAGE,
    ROOT,
    Claim,
    Running,
    ask_to_quit,
    build_stamp,
    default_data_dir,
    find,
    wait_until_free,
)
from .quietlog import LOG, give_missing_streams, log_path, start_log

IDLE_VARIABLE = "MODULAR_RESUME_IDLE_SECONDS"
NO_BROWSER_VARIABLE = "MODULAR_RESUME_NO_BROWSER"
IDLE_SECONDS = 10 * 60.0
START_SECONDS = 90.0
QUIT_SECONDS = 60.0
IMPORT_FAILED = 3
OLDEST_NODE = 22
NODE_PAGE = "https://nodejs.org/"
UPDATING = "Finishing the update"

WEB = PACKAGE / "web"
FRONTEND = ROOT / "frontend"
NO_WINDOW = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0


class LaunchError(Exception):
    def __init__(self, what: str, todo: str, page: str = "") -> None:
        super().__init__(what)
        self.what, self.todo, self.page = what, todo, page


class SetupNeededError(Exception):
    """The program must run uv, since this process runs from the environment that changes."""

    def __init__(self, repair: bool = False) -> None:
        super().__init__()
        self.repair = repair


def tell(*fields: str) -> None:
    line = "\t".join(" ".join(f.split()) for f in fields)
    LOG.info("%s", line.replace("\t", " | "))
    try:
        print(line, flush=True)
    except OSError:
        # The person closed the window, so nobody is waiting for the app.
        raise SystemExit(0) from None


# Packages


def packages_current(folder: Path = ROOT, environment: Path = Path(sys.prefix)) -> bool:
    """Whether the installed packages satisfy uv.lock. Never changes them, and allows extra ones."""
    lock = folder / "uv.lock"
    if not lock.is_file():
        return True
    digest = hashlib.sha256(lock.read_bytes() + (folder / "pyproject.toml").read_bytes())
    wanted = digest.hexdigest()
    note = environment / "modular-resume.json"
    try:
        known = json.loads(note.read_text(encoding="utf-8"))
        if known["lock"] == wanted and all(
            metadata.version(name) == version for name, version in known["packages"].items()
        ):
            return True
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        metadata.PackageNotFoundError,
    ):
        pass
    uv = shutil.which("uv")
    if uv is None:
        return False
    check = run(
        [uv, "sync", "--frozen", "--inexact", "--no-dev", "--check"],
        folder,
        {"UV_PROJECT_ENVIRONMENT": str(environment)},
    )
    if check != 0:
        return False
    places = [p for p in sys.path if Path(p).is_relative_to(environment)]
    installed = {d.name: d.version for d in metadata.distributions(path=places) if d.name}
    note.write_text(json.dumps({"lock": wanted, "packages": installed}), encoding="utf-8")
    return True


def run(command: list[str], folder: Path, extra: dict[str, str] | None = None) -> int:
    """Runs a tool without a console window and keeps the end of its output in the log."""
    try:
        done = subprocess.run(  # noqa: S603
            command,
            cwd=folder,
            env={**os.environ, **(extra or {})},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            creationflags=NO_WINDOW,
        )
    except OSError as error:
        LOG.warning("%s could not run (%s)", Path(command[0]).name, type(error).__name__)
        return -1
    output = done.stdout.decode("utf-8", "replace").strip()[-4000:] if done.returncode else ""
    LOG.info(
        "%s ended with %s\n%s",
        " ".join([Path(command[0]).name, *command[1:]]),
        done.returncode,
        output,
    )
    return done.returncode


# Interface


def newest(places: list[Path]) -> float:
    files = [f for p in places for f in ([p] if p.is_file() else p.rglob("*")) if f.is_file()]
    return max((f.stat().st_mtime for f in files), default=0)


def interface_current(frontend: Path = FRONTEND, web: Path = WEB) -> bool:
    page = web / "index.html"
    if not page.is_file():
        return False
    names = ("src", "public", "index.html", "package-lock.json", "vite.config.ts")
    return newest([frontend / name for name in names]) <= page.stat().st_mtime


def find_node() -> str | None:
    node = shutil.which("node")
    if node is None:
        return None
    try:
        answer = subprocess.run(  # noqa: S603
            [node, "--version"], capture_output=True, creationflags=NO_WINDOW, timeout=30
        )
        major = int(answer.stdout.decode().strip().removeprefix("v").split(".")[0])
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    return node if major >= OLDEST_NODE else None


def build_interface(node: str, frontend: Path = FRONTEND, web: Path = WEB) -> bool:
    """Builds beside the old copy and swaps at the end, so an interrupted build harms nothing."""
    started = time.time()
    installed = frontend / "node_modules" / ".package-lock.json"
    lock = frontend / "package-lock.json"
    if not installed.is_file() or installed.stat().st_mtime < lock.stat().st_mtime:
        npm = Path(node).parent / "node_modules" / "npm" / "bin" / "npm-cli.js"
        command = [node, str(npm)] if npm.is_file() else [shutil.which("npm") or "npm"]
        if run([*command, "ci", "--no-audit", "--no-fund"], frontend) != 0:
            return False
    fresh, old = web.with_name("web.new"), web.with_name("web.old")
    vite = frontend / "node_modules" / "vite" / "bin" / "vite.js"
    if run([node, str(vite), "build", "--outDir", str(fresh), "--emptyOutDir"], frontend) != 0:
        shutil.rmtree(fresh, ignore_errors=True)
        return False
    # Files changed during the build must still count as newer.
    os.utime(fresh / "index.html", (started, started))
    try:
        shutil.rmtree(old, ignore_errors=True)
        if web.is_dir():
            web.rename(old)
        fresh.rename(web)
    except OSError as error:
        LOG.warning("The new interface could not be put in place (%s)", type(error).__name__)
        return False
    shutil.rmtree(old, ignore_errors=True)
    return True


def update_interface() -> None:
    if not FRONTEND.is_dir() or interface_current():
        return
    has_copy = (WEB / "index.html").is_file()
    node = find_node()
    if node is None:
        if has_copy:
            LOG.warning("The interface is older than its source, and Node is not installed")
            return
        raise LaunchError(
            "Modular Resume needs Node to prepare its screens, and it was not found.",
            f"Install Node {OLDEST_NODE} or later, then try again.",
            NODE_PAGE,
        )
    tell("status", UPDATING if has_copy else "Preparing the screens. This happens once.")
    if not build_interface(node) and not has_copy:
        raise LaunchError(
            "The screens of Modular Resume could not be prepared.",
            "Check your internet connection, then try again.",
        )


# Starting


def quit_older(running: Running, data_dir: Path) -> None:
    tell("status", UPDATING)
    ask_to_quit(running)
    if not wait_until_free(data_dir, QUIT_SECONDS):
        raise LaunchError(
            "An older copy of Modular Resume is still finishing something.",
            "Wait a minute, then try again.",
        )


def start_server(data_dir: Path) -> Running:
    windowless = Path(sys.executable).with_name("pythonw.exe")
    python = str(windowless) if windowless.is_file() else sys.executable
    detached = NO_WINDOW
    if sys.platform == "win32":
        detached |= subprocess.CREATE_NEW_PROCESS_GROUP
    server = subprocess.Popen(  # noqa: S603
        [python, "-m", "modular_resume.launch", "--serve", "--data-dir", str(data_dir)],
        cwd=PACKAGE.parent,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=detached,
        start_new_session=sys.platform != "win32",
    )
    end = time.monotonic() + START_SECONDS
    while time.monotonic() < end:
        if running := find(data_dir):
            return running
        code = server.poll()
        if code == IMPORT_FAILED:
            raise SetupNeededError(repair=True)
        # Zero means another start took the folder first, and that one will answer.
        if code:
            break
        time.sleep(0.1)
    raise LaunchError(
        "Modular Resume did not start.", "Try again. If it keeps happening, open the log."
    )


def open_app(running: Running) -> None:
    LOG.info("Opening %s", running.url)
    if not os.environ.get(NO_BROWSER_VARIABLE):
        webbrowser.open(running.url)


def launch(data_dir: Path) -> None:
    running = find(data_dir)
    if running and running.launched and running.build != build_stamp():
        quit_older(running, data_dir)
        running = None
    if running is None:
        if not packages_current():
            raise SetupNeededError
        update_interface()
        running = start_server(data_dir)
    open_app(running)


def serve(data_dir: Path) -> int:
    try:
        from .api import cli
    except ImportError:
        LOG.exception("A package is missing or damaged")
        return IMPORT_FAILED
    claim = Claim(data_dir)
    if not claim.take():
        return 0
    try:
        try:
            idle = float(os.environ.get(IDLE_VARIABLE, IDLE_SECONDS))
        except ValueError:
            idle = IDLE_SECONDS
        # A tab left from the last run waits at the old port, so that one is worth a short wait.
        listener = cli.open_listener(cli.last_port(data_dir), patience=2)
        LOG.info("Started on port %s", listener.getsockname()[1])
        cli.serve(claim, listener, launched=True, idle_seconds=idle)
        LOG.info("Stopped")
    finally:
        claim.release()
    return 0


def main() -> int:
    give_missing_streams()
    if sys.stdout and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="modular_resume.launch")
    parser.add_argument("--data-dir", type=Path, default=None)
    parser.add_argument("--serve", action="store_true")
    parser.add_argument("--after-setup", action="store_true", help="uv has just run")
    args = parser.parse_args()
    data_dir = (args.data_dir or default_data_dir()).absolute()
    try:
        data_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        tell(
            "error",
            f"Your library folder could not be opened: {data_dir}",
            "Check that it exists and is not read-only.",
        )
        return 1
    start_log(data_dir)
    if args.serve:
        return serve(data_dir)
    log = str(log_path(data_dir))
    try:
        launch(data_dir)
    except SetupNeededError as needed:
        if args.after_setup:
            tell(
                "error",
                "Modular Resume could not finish setting up.",
                "Check your internet connection, then try again.",
                log,
            )
            return 1
        tell("repair" if needed.repair else "setup", UPDATING)
        return 0
    except LaunchError as error:
        tell("error", error.what, error.todo, log, error.page)
        return 1
    tell("done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
