"""Bringing the app up to date before it starts, with the tools replaced by stand-ins."""

import json
import logging
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from modular_resume import launch, quietlog
from modular_resume.instance import Running

BACKEND = Path(__file__).resolve().parents[3] / "backend"


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    root = tmp_path / "My Apps (new)"
    (root / "env").mkdir(parents=True)
    (root / "uv.lock").write_text("locked")
    (root / "pyproject.toml").write_text("project")
    return root


def note(folder: Path) -> dict[str, object]:
    found: dict[str, object] = json.loads((folder / "env" / "modular-resume.json").read_text())
    return found


def test_the_first_look_asks_uv_and_later_ones_do_not(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[list[str]] = []
    monkeypatch.setattr(launch.shutil, "which", lambda name: name)
    monkeypatch.setattr(launch, "run", lambda command, *_: asked.append(command) or 0)
    for _ in range(3):
        assert launch.packages_current(folder, folder / "env")
    assert asked == [["uv", "sync", "--frozen", "--inexact", "--no-dev", "--check"]]
    (folder / "uv.lock").write_text("a newer lock")
    assert launch.packages_current(folder, folder / "env")
    assert len(asked) == 2


def test_a_changed_or_missing_package_is_noticed(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(launch.shutil, "which", lambda name: name)
    monkeypatch.setattr(launch, "run", lambda *_: 0)
    assert launch.packages_current(folder, folder / "env")
    for packages in ({"pydantic": "0.0.1"}, {"not-installed-here": "1"}):
        content = {**note(folder), "packages": packages}
        (folder / "env" / "modular-resume.json").write_text(json.dumps(content))
        monkeypatch.setattr(launch, "run", lambda *_: 1)
        assert not launch.packages_current(folder, folder / "env")


def test_missing_uv_means_setup_only_when_something_changed(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(launch.shutil, "which", lambda name: name)
    monkeypatch.setattr(launch, "run", lambda *_: 0)
    launch.packages_current(folder, folder / "env")
    monkeypatch.setattr(launch.shutil, "which", lambda name: None)
    assert launch.packages_current(folder, folder / "env")
    (folder / "uv.lock").write_text("a newer lock")
    assert not launch.packages_current(folder, folder / "env")


@pytest.fixture
def screens(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An interface source with nothing built yet, and Node replaced by a stand-in."""
    frontend, web = tmp_path / "frontend", tmp_path / "web"
    (frontend / "src").mkdir(parents=True)
    (frontend / "src" / "main.tsx").write_text("one")
    (frontend / "src" / "extra.tsx").write_text("extra")
    monkeypatch.setattr(launch, "FRONTEND", frontend)
    monkeypatch.setattr(launch, "WEB", web)
    monkeypatch.setattr(launch, "find_node", lambda: "node")
    monkeypatch.setattr(launch, "node_packages_current", lambda _: True)
    monkeypatch.setattr(launch, "run", vite)
    monkeypatch.setattr(launch.time, "sleep", lambda _: None)
    builds.clear()
    return web


builds: list[str] = []


def vite(command: list[str], folder: Path, *_: object) -> int:
    out = Path(command[command.index("--outDir") + 1])
    out.mkdir(exist_ok=True)
    text = (folder / "src" / "main.tsx").read_text()
    (out / "index.html").write_text(text)
    builds.append(text)
    return 0


def shown(web: Path) -> str:
    return (web / "index.html").read_text()


def test_without_node_the_window_says_what_to_do(
    screens: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(launch, "find_node", lambda: None)
    with pytest.raises(launch.LaunchError) as refused:
        launch.prepare_interface()
    assert "Install Node" in refused.value.todo
    assert refused.value.page == "https://nodejs.org/"


def test_the_interface_follows_content_and_not_dates(
    screens: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    def update() -> None:
        assert launch.prepare_interface()
        launch.use_prepared_interface()

    source = screens.parent / "frontend" / "src"
    update()
    update()
    assert (builds, shown(screens)) == (["one"], "one")
    # A ZIP brings files that are older than the last build.
    (source / "main.tsx").write_text("two")
    os.utime(source / "main.tsx", (1, 1))
    update()
    assert (builds, shown(screens)) == (["one", "two"], "two")
    (source / "extra.tsx").unlink()
    update()
    assert len(builds) == 3
    (source / "main.test.tsx").write_text("a test changes no screen")
    os.utime(source / "main.tsx")
    update()
    assert len(builds) == 3
    # A build by hand has no hash, so it is replaced once and then left alone.
    (screens / launch.HASH_FILE).unlink()
    update()
    update()
    assert len(builds) == 4
    assert "status\tFinishing the update\n" in capsys.readouterr().out


def test_an_old_interface_is_used_when_it_cannot_be_rebuilt(
    screens: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    screens.mkdir()
    (screens / "index.html").write_text("before")
    monkeypatch.setattr(launch, "run", lambda *_: 1)
    assert not launch.prepare_interface()
    launch.use_prepared_interface()
    monkeypatch.setattr(launch, "find_node", lambda: None)
    assert launch.prepare_interface()
    launch.use_prepared_interface()
    assert shown(screens) == "before"


def test_a_build_does_not_touch_the_screens_in_use(screens: Path) -> None:
    screens.mkdir()
    (screens / "index.html").write_text("before")
    assert launch.prepare_interface()
    assert shown(screens) == "before"
    launch.use_prepared_interface()
    assert shown(screens) == "one"
    assert sorted(p.name for p in screens.parent.iterdir()) == ["frontend", "web"]


@pytest.mark.parametrize("stuck", ["web", "web.new"])
def test_a_refused_swap_keeps_the_earlier_screens(
    screens: Path, monkeypatch: pytest.MonkeyPatch, stuck: str
) -> None:
    screens.mkdir()
    (screens / "index.html").write_text("before")
    launch.prepare_interface()
    real = Path.rename

    def refuse(self: Path, target: Path) -> Path:
        if self.name == stuck:
            raise PermissionError("in use")
        return real(self, target)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "rename", refuse)
        launch.use_prepared_interface()
    assert shown(screens) == "before"
    # The finished build waits for the next start.
    assert launch.prepare_interface()
    launch.use_prepared_interface()
    assert (builds, shown(screens)) == (["one"], "one")


def test_a_start_ended_in_the_middle_of_a_swap_is_mended(
    screens: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    old = screens.with_name("web.old")
    old.mkdir()
    (old / "index.html").write_text("before")
    monkeypatch.setattr(launch, "find_node", lambda: None)
    assert launch.prepare_interface()
    assert shown(screens) == "before"
    assert not old.exists()


def test_the_app_never_starts_without_screens(screens: Path) -> None:
    with pytest.raises(launch.LaunchError, match="missing"):
        launch.use_prepared_interface()


def test_node_packages_are_compared_by_version(tmp_path: Path) -> None:
    def lists(installed: dict[str, object] | None) -> bool:
        wanted = {
            "": {"version": "0"},
            "node_modules/a": {"version": "2"},
            "node_modules/for-mac": {"version": "1", "optional": True},
        }
        (tmp_path / "package-lock.json").write_text(json.dumps({"packages": wanted}))
        listed = tmp_path / "node_modules" / ".package-lock.json"
        listed.parent.mkdir(exist_ok=True)
        listed.write_text("" if installed is None else json.dumps({"packages": installed}))
        return launch.node_packages_current(tmp_path)

    assert lists({"node_modules/a": {"version": "2"}, "node_modules/more": {"version": "1"}})
    assert not lists({"node_modules/a": {"version": "1"}})
    assert not lists({})
    assert not lists(None)


class Steps:
    """Records what a launch does, in order."""

    def __init__(self, patch: pytest.MonkeyPatch, environment: Path) -> None:
        self.done: list[str] = []
        self.running: Running | None = None
        self.packages = self.screens = self.available = True
        self.unlocked = False
        environment.mkdir(exist_ok=True)
        patch.setattr(launch.sys, "prefix", str(environment))
        patch.setattr(launch, "find", lambda _: self.running)
        patch.setattr(launch, "build_stamp", lambda: "now")
        patch.setattr(launch, "unlocked_copy_runs", lambda _: self.unlocked)
        patch.setattr(launch, "packages_current", lambda: self.packages)
        patch.setattr(launch, "prepare_interface", lambda: self.note("prepare", self.screens))
        patch.setattr(launch, "packages_available", lambda: self.note("trial", self.available))
        patch.setattr(launch, "quit_older", lambda *_: self.note("quit", None))
        patch.setattr(launch, "use_prepared_interface", lambda: self.note("swap", None))
        patch.setattr(launch, "start_server", lambda _: self.note("start", Running("new", 2, "now", True)))  # fmt: skip
        patch.setattr(launch, "open_app", lambda running: self.note(f"open {running.id}", None))

    def note[T](self, step: str, answer: T) -> T:
        self.done.append(step)
        return answer


@pytest.fixture
def steps(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Steps:
    return Steps(monkeypatch, tmp_path / "env")


@pytest.mark.parametrize(
    ("launched", "build", "wanted"),
    [
        (True, "old", ["prepare", "quit", "swap", "start", "open new"]),
        (True, "now", ["open x"]),
        (False, "old", ["open x"]),
    ],
)
def test_only_an_older_copy_from_the_launcher_is_replaced(
    steps: Steps, tmp_path: Path, launched: bool, build: str, wanted: list[str]
) -> None:
    steps.running = Running("x", 1, build, launched)
    launch.launch(tmp_path)
    assert steps.done == wanted


@pytest.mark.parametrize("problem", ["screens", "available"])
def test_an_update_that_cannot_work_leaves_the_older_copy_running(
    steps: Steps, tmp_path: Path, problem: str
) -> None:
    steps.running = Running("x", 1, "old", True)
    steps.packages = False
    setattr(steps, problem, False)
    launch.launch(tmp_path)
    assert "quit" not in steps.done
    assert steps.done[-1] == "open x"


def test_the_older_copy_stops_only_after_a_trial_of_the_packages(
    steps: Steps, tmp_path: Path
) -> None:
    steps.running = Running("x", 1, "old", True)
    steps.packages = False
    with pytest.raises(launch.SetupNeededError):
        launch.launch(tmp_path)
    assert steps.done == ["prepare", "trial", "quit"]
    # When the change then fails after all, the packages from before are used.
    steps.running = None
    steps.done.clear()
    launch.launch(tmp_path, setup_failed=True)
    assert steps.done == ["prepare", "swap", "start", "open new"]


def test_a_copy_from_before_the_lock_is_named_and_left_running(
    steps: Steps, tmp_path: Path
) -> None:
    steps.unlocked = True
    with pytest.raises(launch.LaunchError) as refused:
        launch.launch(tmp_path)
    assert refused.value.what == "An older copy of Modular Resume is already running."
    assert refused.value.todo == "Close its terminal window, then try again."
    assert not steps.done


def test_two_launches_take_turns(
    steps: Steps, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    inside, most = 0, 0

    def build(*_: object) -> None:
        nonlocal inside, most
        inside += 1
        most = max(most, inside)
        time.sleep(0.3)
        inside -= 1

    monkeypatch.setattr(launch, "update_and_start", build)
    threads = [threading.Thread(target=launch.launch, args=(tmp_path,)) for _ in range(3)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert most == 1


def test_the_log_stays_small_and_leaves_out_what_errors_quote(tmp_path: Path) -> None:
    path = tmp_path / "app.log"
    handler = quietlog.BoundedFile(path, limit=4000)
    handler.setFormatter(quietlog.WithoutMessages("%(message)s"))
    logger = logging.getLogger("quiet-test")
    logger.propagate = False
    logger.addHandler(handler)
    try:
        try:
            raise ValueError("Rowan Okafor-Lind")
        except ValueError as cause:
            raise RuntimeError("rowan@example.com") from cause
    except RuntimeError:
        logger.exception("It failed")
    text = path.read_text()
    assert "ValueError" in text and "RuntimeError" in text
    assert "Rowan" not in text.replace('raise ValueError("Rowan', "")
    assert "rowan@" not in text.replace('raise RuntimeError("rowan@', "")
    for n in range(1000):
        logger.warning("line %s", n)
    assert path.stat().st_size < 4100
    assert path.read_text().endswith("line 999\n")


def test_launch_needs_no_installed_package(tmp_path: Path) -> None:
    """-S -I leaves only the standard library, as in a broken environment."""
    code = (
        f"import sys; sys.path.insert(0, {str(BACKEND)!r}); import modular_resume.launch as l;"
        f"sys.argv = ['x', '--serve', '--data-dir', {str(tmp_path)!r}]; sys.exit(l.main())"
    )
    done = subprocess.run([sys.executable, "-S", "-I", "-c", code], capture_output=True, text=True)
    assert done.returncode == launch.IMPORT_FAILED, done.stderr
    assert "A package is missing or damaged" in (tmp_path / "app.log").read_text()
