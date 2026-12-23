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
    CLOSE_IT,
    PACKAGE,
    ROOT,
    UNLOCKED_COPY,
    Claim,
    Running,
    ask_to_quit,
    build_stamp,
    default_data_dir,
    find,
    unlocked_copy_runs,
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
CHECK_AND_RETRY = (
    "Check your internet connection and free disk space, then try again. "
    "If it keeps happening, open the log."
)

WEB = PACKAGE / "web"
FRONTEND = ROOT / "frontend"
HASH_FILE = "source-hash.txt"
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


def packages_available(environment: Path = Path(sys.prefix)) -> bool:
    """Installs the new packages in a throwaway environment and loads the app from it.

    The running copy keeps its files open, so it must stop before the real change. This proves the
    change can work first, and leaves every download in uv's cache.
    """
    uv = shutil.which("uv")
    if uv is None:
        return False
    trial = environment / "trial"
    python = trial / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    try:
        return (
            run(
                [uv, "sync", "--frozen", "--no-dev", "--python", sys.executable],
                ROOT,
                {"UV_PROJECT_ENVIRONMENT": str(trial)},
            )
            == 0
            and run([str(python), "-c", "import modular_resume.api.cli"], PACKAGE.parent) == 0
        )
    finally:
        shutil.rmtree(trial, ignore_errors=True)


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


def source_hash(frontend: Path) -> str:
    """Names the interface source by content, because an update may bring files with old dates."""
    digest = hashlib.sha256()
    names = ("src", "public", "index.html", "package.json", "package-lock.json")
    for name in (*names, "tsconfig.json", "vite.config.ts"):
        place = frontend / name
        for file in [place] if place.is_file() else sorted(place.rglob("*")):
            if file.is_file() and ".test." not in file.name:
                digest.update(f"{file.relative_to(frontend).as_posix()}\0".encode())
                digest.update(hashlib.sha256(file.read_bytes()).digest())
    return digest.hexdigest()


def built_from(web: Path) -> str | None:
    """The source hash of a complete copy. Empty for one built by hand, which is built once more."""
    if not (web / "index.html").is_file():
        return None
    try:
        return (web / HASH_FILE).read_text(encoding="utf-8")
    except OSError:
        return ""


def node_packages_current(frontend: Path) -> bool:
    """Compares versions with the list npm writes at the end of an install."""
    try:
        wanted = json.loads((frontend / "package-lock.json").read_text(encoding="utf-8"))
        listed = frontend / "node_modules" / ".package-lock.json"
        installed = json.loads(listed.read_text(encoding="utf-8"))["packages"]
        return all(
            installed[name]["version"] == package["version"]
            if name in installed
            # Packages for other systems are optional and left out.
            else package.get("optional", False)
            for name, package in wanted["packages"].items()
            if name
        )
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False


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


def build_interface(node: str, frontend: Path, fresh: Path) -> bool:
    """Builds into `fresh`. Its hash is written last, so an interrupted build never counts."""
    source = source_hash(frontend)
    if not node_packages_current(frontend):
        npm = Path(node).parent / "node_modules" / "npm" / "bin" / "npm-cli.js"
        command = [node, str(npm)] if npm.is_file() else [shutil.which("npm") or "npm"]
        if run([*command, "ci", "--no-audit", "--no-fund"], frontend) != 0:
            return False
    vite = frontend / "node_modules" / "vite" / "bin" / "vite.js"
    if run([node, str(vite), "build", "--outDir", str(fresh), "--emptyOutDir"], frontend) != 0:
        shutil.rmtree(fresh, ignore_errors=True)
        return False
    (fresh / HASH_FILE).write_text(source, encoding="utf-8")
    return True


def beside(web: Path, name: str) -> Path:
    return web.with_name(f"{web.name}.{name}")


def prepare_interface() -> bool:
    """Has the newest screens ready without touching those in use. False when a build failed."""
    if not FRONTEND.is_dir():
        return True
    recover_interface()
    current, fresh = built_from(WEB), beside(WEB, "new")
    if source_hash(FRONTEND) in (current, built_from(fresh)):
        return True
    node = find_node()
    if node is None:
        if current is not None:
            LOG.warning("The interface may be older than its source, and Node is not installed")
            return True
        raise LaunchError(
            "Modular Resume needs Node to prepare its screens, and it was not found.",
            f"Install Node {OLDEST_NODE} or later, then try again.",
            NODE_PAGE,
        )
    first = current is None
    tell("status", "Preparing the screens. This happens once." if first else UPDATING)
    if build_interface(node, FRONTEND, fresh):
        return True
    if first:
        raise LaunchError("The screens of Modular Resume could not be prepared.", CHECK_AND_RETRY)
    return False


def recover_interface() -> None:
    """Brings back the copy that an interrupted swap left aside."""
    old = beside(WEB, "old")
    if built_from(WEB) is None and built_from(old) is not None:
        LOG.warning("Bringing back the earlier interface")
        shutil.rmtree(WEB, ignore_errors=True)
        move(old, WEB)


def move(source: Path, target: Path) -> bool:
    """Virus scanners hold new files open for a moment, so a refusal is tried again."""
    for wait in (0.1, 0.2, 0.4, 0.8, 0):
        try:
            source.rename(target)
            return True
        except OSError as error:
            LOG.warning("%s could not be moved (%s)", source.name, type(error).__name__)
            time.sleep(wait)
    return False


def use_prepared_interface() -> None:
    fresh, old = beside(WEB, "new"), beside(WEB, "old")
    if FRONTEND.is_dir() and built_from(fresh) == source_hash(FRONTEND):
        shutil.rmtree(old, ignore_errors=True)
        if not WEB.is_dir() or move(WEB, old):
            move(fresh, WEB)
        recover_interface()
    if built_from(WEB) is None:
        raise LaunchError(
            "The screens of Modular Resume are missing.",
            "Restart your computer, then try again. If it keeps happening, open the log.",
        )
    shutil.rmtree(old, ignore_errors=True)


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


def usable(running: Running | None) -> bool:
    """A copy from a terminal is left alone, whatever its age."""
    return running is not None and (not running.launched or running.build == build_stamp())


def launch(data_dir: Path, setup_failed: bool = False) -> None:
    running = find(data_dir)
    if running and usable(running):
        return open_app(running)
    turn = Claim(Path(sys.prefix), "launch.lock")
    if not turn.take():
        tell("status", "Waiting for another start to finish")
        while not turn.take():
            time.sleep(0.2)
    try:
        update_and_start(data_dir, setup_failed)
    finally:
        turn.release()


def update_and_start(data_dir: Path, setup_failed: bool) -> None:
    running = find(data_dir)
    if running and usable(running):
        return open_app(running)
    if running is None and unlocked_copy_runs(data_dir):
        raise LaunchError(UNLOCKED_COPY, CLOSE_IT)
    # After a failed setup, the packages from before may still do.
    current = setup_failed or packages_current()
    screens = prepare_interface()
    if running:
        # The older copy is stopped only when what replaces it is known to work.
        if not (screens and (current or packages_available())):
            LOG.warning("The update could not be prepared, so the older copy stays")
            return open_app(running)
        quit_older(running, data_dir)
    if not current:
        raise SetupNeededError
    use_prepared_interface()
    open_app(start_server(data_dir))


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
    parser.add_argument("--setup-failed", action="store_true", help="uv has just failed")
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
        launch(data_dir, args.setup_failed)
    except SetupNeededError as needed:
        if args.after_setup or args.setup_failed:
            tell(
                "error",
                "Modular Resume could not finish setting up.",
                CHECK_AND_RETRY,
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
