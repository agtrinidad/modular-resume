"""Bringing the app up to date before it starts, with the tools replaced by stand-ins."""

import json
import logging
import os
import subprocess
import sys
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
    frontend, web = tmp_path / "frontend", tmp_path / "web"
    (frontend / "src").mkdir(parents=True)
    (frontend / "src" / "main.tsx").write_text("source")
    monkeypatch.setattr(launch, "FRONTEND", frontend)
    monkeypatch.setattr(launch, "WEB", web)
    monkeypatch.setattr(launch, "interface_current", lambda: launch_current(frontend, web))
    return web


launch_current = launch.interface_current


def built(web: Path, age: float = 0) -> None:
    web.mkdir()
    (web / "index.html").write_text("built")
    os.utime(web / "index.html", (time.time() - age, time.time() - age))


def test_without_node_the_window_says_what_to_do(
    screens: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(launch, "find_node", lambda: None)
    with pytest.raises(launch.LaunchError) as refused:
        launch.update_interface()
    assert "Install Node" in refused.value.todo
    assert refused.value.page == "https://nodejs.org/"


def test_an_old_interface_is_used_when_it_cannot_be_rebuilt(
    screens: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    built(screens, age=3600)
    monkeypatch.setattr(launch, "find_node", lambda: None)
    launch.update_interface()
    monkeypatch.setattr(launch, "find_node", lambda: "node")
    monkeypatch.setattr(launch, "build_interface", lambda node: False)
    launch.update_interface()
    assert (screens / "index.html").read_text() == "built"


def test_only_newer_source_is_built(
    screens: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    calls: list[str] = []
    monkeypatch.setattr(launch, "find_node", lambda: "node")
    monkeypatch.setattr(launch, "build_interface", lambda node: calls.append(node) or True)
    built(screens, age=-60)
    launch.update_interface()
    assert not calls
    os.utime(screens / "index.html", (1, 1))
    launch.update_interface()
    assert calls == ["node"]
    assert capsys.readouterr().out == "status\tFinishing the update\n"


def test_a_failed_build_leaves_the_old_interface(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    web, frontend = tmp_path / "web", tmp_path / "frontend"
    built(web)
    (frontend / "node_modules").mkdir(parents=True)
    (frontend / "package-lock.json").write_text("{}")
    monkeypatch.setattr(launch, "run", lambda *_: 1)
    assert not launch.build_interface("node", frontend, web)
    assert (web / "index.html").read_text() == "built"


@pytest.mark.parametrize(
    ("launched", "build", "replaced"),
    [(True, "old", True), (True, "now", False), (False, "old", False)],
)
def test_only_an_older_copy_from_the_launcher_is_replaced(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, launched: bool, build: str, replaced: bool
) -> None:
    done: list[str] = []
    monkeypatch.setattr(launch, "find", lambda _: Running("x", 1, build, launched))
    monkeypatch.setattr(launch, "build_stamp", lambda: "now")
    monkeypatch.setattr(launch, "ask_to_quit", lambda _: done.append("quit"))
    monkeypatch.setattr(launch, "wait_until_free", lambda *_: True)
    monkeypatch.setattr(launch, "packages_current", lambda: True)
    monkeypatch.setattr(launch, "update_interface", lambda: None)
    monkeypatch.setattr(launch, "start_server", lambda _: done.append("start") or Running("y", 2, "now", True))  # fmt: skip
    monkeypatch.setattr(launch, "open_app", lambda running: done.append(running.id))
    launch.launch(tmp_path)
    assert done == (["quit", "start", "y"] if replaced else ["x"])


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
