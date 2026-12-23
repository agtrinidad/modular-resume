"""The real Modular Resume.exe, always with a temporary data folder and a temporary memory."""

import importlib.util
import os
import shutil
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from modular_resume import instance

ROOT = Path(__file__).resolve().parents[3]
PROGRAM = ROOT / "Modular Resume.exe"
ON_WINDOWS = pytest.mark.skipif(sys.platform != "win32", reason="The program is for Windows")
CAN_START = pytest.mark.skipif(
    sys.platform != "win32"
    or not (ROOT / ".venv" / "Scripts" / "pythonw.exe").is_file()
    or not (ROOT / "backend" / "modular_resume" / "web" / "index.html").is_file(),
    reason="Needs this folder's own environment and a built interface",
)


def test_the_program_is_small_and_built_from_this_source() -> None:
    spec = importlib.util.spec_from_file_location("build", ROOT / "launcher" / "build.py")
    assert spec and spec.loader
    build = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build)
    data = PROGRAM.read_bytes()
    assert len(data) < 500_000
    assert build.source_stamp().encode() in data, "Run launcher/build.py"


@pytest.fixture
def places(tmp_path: Path) -> dict[str, str]:
    return {
        "MODULAR_RESUME_DATA_DIR": str(tmp_path / "my data (test)"),
        "MODULAR_RESUME_LAUNCHER_DIR": str(tmp_path / "memory"),
        "MODULAR_RESUME_NO_BROWSER": "1",
        "MODULAR_RESUME_IDLE_SECONDS": "600",
        # No uv from the real user folders.
        "USERPROFILE": str(tmp_path / "user"),
        "LOCALAPPDATA": str(tmp_path / "local"),
    }


@pytest.fixture
def data(places: dict[str, str]) -> Iterator[Path]:
    folder = Path(places["MODULAR_RESUME_DATA_DIR"])
    folder.mkdir()
    # The app prefers its last port, so a record keeps the tests off the one a real copy uses.
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    instance.write_record(folder, instance.Running("gone", port, "", True))
    yield folder
    assert (last := instance.read_record(folder)) and last.port != instance.DEFAULT_PORT
    if running := instance.find(folder):
        instance.ask_to_quit(running)
    if folder.is_dir():
        assert instance.wait_until_free(folder, 20)


def pretend_folder(tmp_path: Path) -> Path:
    """Enough of the app for the program to recognize it, in a folder with an awkward name."""
    app = tmp_path / "My Apps (new) & é" / "modular resume"
    (app / "backend" / "modular_resume").mkdir(parents=True)
    (app / "backend" / "modular_resume" / "launch.py").touch()
    (app / "uv.lock").touch()
    shutil.copy2(PROGRAM, app)
    return app


BARE_PATH = os.path.join(os.environ.get("SYSTEMROOT", r"C:\Windows"), "System32")


@ON_WINDOWS
@pytest.mark.parametrize("broken", [False, True])
def test_missing_uv_is_explained(tmp_path: Path, places: dict[str, str], broken: bool) -> None:
    from .desktop import Double

    app = pretend_folder(tmp_path)
    if broken:
        # An environment whose Python has been removed must be set up again, not started.
        (app / ".venv" / "Scripts").mkdir(parents=True)
        (app / ".venv" / "Scripts" / "pythonw.exe").touch()
        (app / ".venv" / "pyvenv.cfg").write_text("home = C:\\Gone\n")
    double = Double(app / PROGRAM.name, {**places, "PATH": BARE_PATH})
    try:
        double.wait_for_text("Modular Resume needs uv", 20)
        double.wait_for_text("Open its page", 5)
        double.close()
        assert double.wait(10) == 0
    finally:
        double.finish()
    assert not double.foreign


@ON_WINDOWS
def test_a_copy_that_knows_no_folder_asks_for_it(tmp_path: Path, places: dict[str, str]) -> None:
    from .desktop import Double

    desktop = tmp_path / "Desktop"
    desktop.mkdir()
    double = Double(Path(shutil.copy2(PROGRAM, desktop)), places)
    try:
        double.wait_for_text("Modular Resume could not find its folder", 20)
        double.wait_for_text("Choose the folder", 5)
        double.close()
        assert double.wait(10) == 0
    finally:
        double.finish()


@CAN_START
def test_double_clicks_start_one_app_without_a_console(
    tmp_path: Path, places: dict[str, str], data: Path
) -> None:
    from .desktop import Double

    both = [Double(PROGRAM, places) for _ in range(2)]
    try:
        assert [double.wait(90) for double in both] == [0, 0]
    finally:
        for double in both:
            double.finish()
    running = instance.find(data)
    assert running and running.launched
    assert (data / "app.log").read_text().count("Started on port") == 1

    # A copy elsewhere remembers the folder and opens the same app.
    desktop = tmp_path / "Desktop"
    desktop.mkdir()
    third = Double(Path(shutil.copy2(PROGRAM, desktop)), places)
    try:
        assert third.wait(30) == 0
    finally:
        third.finish()
    assert instance.find(data) == running

    # A terminal start on the same data folder joins it too.
    done = subprocess.run(
        [sys.executable, "-m", "modular_resume.api.cli", "--no-browser", "--data-dir", str(data)],
        cwd=ROOT / "backend", capture_output=True, text=True, timeout=60,
    )  # fmt: skip
    assert f"already running at {running.url}" in done.stdout

    for double in [*both, third]:
        assert not double.foreign, "A window other than the program's own appeared"


@CAN_START
def test_a_started_app_stops_when_left_alone(places: dict[str, str], data: Path) -> None:
    from .desktop import Double

    double = Double(PROGRAM, {**places, "MODULAR_RESUME_IDLE_SECONDS": "2"})
    try:
        assert double.wait(90) == 0
    finally:
        double.finish()
    end = time.monotonic() + 20
    while "Stopped" not in (log := (data / "app.log").read_text()):
        assert time.monotonic() < end, log
        time.sleep(0.1)
    assert instance.wait_until_free(data, 10)


@CAN_START
def test_an_unusable_data_folder_is_explained(tmp_path: Path, places: dict[str, str]) -> None:
    from .desktop import Double

    file = tmp_path / "a file"
    file.touch()
    double = Double(PROGRAM, {**places, "MODULAR_RESUME_DATA_DIR": str(file)})
    try:
        double.wait_for_text("Your library folder could not be opened", 60)
        double.close()
        assert double.wait(10) == 0
    finally:
        double.finish()


COMPILER = Path(r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe")
PRETEND_UV = """
using System.Diagnostics;
class Uv {
    static int Main() {
        if (System.Environment.GetEnvironmentVariable("PRETEND_UV") == "fail") return 1;
        var info = new ProcessStartInfo("ping.exe", "-n 120 127.0.0.1") { UseShellExecute = false };
        Process.Start(info).WaitForExit();
        return 0;
    }
}
"""


@pytest.fixture
def pretend_uv(tmp_path: Path, places: dict[str, str]) -> dict[str, str]:
    if not COMPILER.is_file():
        pytest.skip("Needs the compiler that comes with Windows")
    tools = tmp_path / "tools"
    tools.mkdir()
    (tools / "uv.cs").write_text(PRETEND_UV)
    subprocess.run(
        [str(COMPILER), "/nologo", f"/out:{tools / 'uv.exe'}", str(tools / "uv.cs")], check=True
    )
    return {**places, "PATH": f"{tools};{BARE_PATH}"}


@ON_WINDOWS
@pytest.mark.parametrize("killed", [False, True])
def test_closing_the_window_ends_everything_it_started(
    tmp_path: Path, pretend_uv: dict[str, str], killed: bool
) -> None:
    from .desktop import Double, processes

    double = Double(pretend_folder(tmp_path) / PROGRAM.name, pretend_uv)
    try:
        double.wait_for_text("Setting up Modular Resume", 20)
        end = time.monotonic() + 20
        while "PING.EXE" not in {name.upper() for name in double.family.values()}:
            assert time.monotonic() < end, double.family
            time.sleep(0.05)
        if killed:
            double.process.kill()
        else:
            double.close()
        double.wait(10)
    finally:
        double.finish()
    end = time.monotonic() + 5
    started = set(double.family.items())
    while left := started & {(pid, name) for pid, _, name in processes()}:
        assert time.monotonic() < end, left
        time.sleep(0.05)
    assert not double.foreign


@ON_WINDOWS
def test_a_failed_setup_names_more_than_the_internet(
    tmp_path: Path, pretend_uv: dict[str, str]
) -> None:
    from .desktop import Double

    double = Double(pretend_folder(tmp_path) / PROGRAM.name, {**pretend_uv, "PRETEND_UV": "fail"})
    try:
        double.wait_for_text("Modular Resume could not be set up", 20)
        double.wait_for_text("internet connection and free disk space, then try again. If it", 5)
        double.close()
        assert double.wait(10) == 0
    finally:
        double.finish()
