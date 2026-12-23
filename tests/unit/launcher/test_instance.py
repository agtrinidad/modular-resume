"""One running app per data folder, whatever the file beside it claims."""

import http.server
import json
import os
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from modular_resume import instance
from modular_resume.api import cli
from modular_resume.api.cli import last_port, open_listener
from modular_resume.instance import Claim, Running, find, read_record, wait_for, write_record

BACKEND = Path(__file__).resolve().parents[3] / "backend"


def app(data_dir: Path, *more: str) -> "subprocess.Popen[str]":
    return subprocess.Popen(
        [sys.executable, "-m", "modular_resume.api.cli", "--no-browser", "--data-dir", str(data_dir), *more],
        cwd=BACKEND,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )  # fmt: skip


def quit_all(data_dir: Path, *running: "subprocess.Popen[str]") -> None:
    if found := find(data_dir):
        instance.ask_to_quit(found)
    for process in running:
        try:
            process.wait(20)
        except subprocess.TimeoutExpired:
            process.kill()
            raise


def test_a_second_claim_is_refused_until_the_first_ends(tmp_path: Path) -> None:
    first, second = Claim(tmp_path), Claim(tmp_path)
    assert first.take()
    assert not second.take()
    first.release()
    assert second.take()
    second.release()


@pytest.mark.parametrize(
    "text", ["", "{", "[]", "null", '{"id": "x"}', '{"id":"","port":80,"build":"","launched":true}',
             '{"id":"x","port":99999999,"build":"","launched":true}']
)  # fmt: skip
def test_a_damaged_record_counts_as_none(tmp_path: Path, text: str) -> None:
    (tmp_path / "running.json").write_text(text)
    assert read_record(tmp_path) is None
    assert find(tmp_path) is None


def test_a_record_whose_app_is_gone_is_not_believed_but_keeps_the_port(tmp_path: Path) -> None:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    write_record(tmp_path, Running("gone", port, "b", True))
    assert find(tmp_path) is None
    assert last_port(tmp_path) == port


@contextmanager
def stranger(answer: bytes) -> Iterator[int]:
    """Another program that gives the same answer to everything."""

    class Stranger(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(200)
            self.end_headers()
            self.wfile.write(answer)

        def log_message(self, format: str, *args: object) -> None:
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Stranger)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_port
    server.shutdown()
    server.server_close()


@pytest.mark.parametrize("answer", [b"<html>hello</html>", b'{"instance": "someone else"}', b"[]"])
def test_another_program_on_the_port_is_not_the_app(tmp_path: Path, answer: bytes) -> None:
    with stranger(answer) as port:
        write_record(tmp_path, Running("mine", port, "b", True))
        assert find(tmp_path) is None


OLD_STATUS = b'{"version": "0.1.0", "renderer": "typst", "has_documents": true}'


@pytest.mark.parametrize(
    ("answer", "found"),
    [
        (OLD_STATUS, True),
        (OLD_STATUS[:-1] + b', "instance": "x"}', False),
        (b"<html>hello</html>", False),
        (b"[]", False),
    ],
)
def test_a_copy_without_a_lock_is_noticed_for_the_usual_folder_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, answer: bytes, found: bool
) -> None:
    usual = tmp_path / "usual"
    monkeypatch.setattr(instance, "usual_data_dir", lambda: usual)
    with stranger(answer) as port:
        assert instance.unlocked_copy_runs(usual, port) is found
        assert not instance.unlocked_copy_runs(tmp_path / "another", port)
    assert not instance.unlocked_copy_runs(usual, port)


def test_a_terminal_start_refuses_beside_a_copy_without_a_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cli, "unlocked_copy_runs", lambda _: True)
    monkeypatch.setattr(
        sys, "argv", ["modular-resume", "--no-browser", "--data-dir", str(tmp_path)]
    )
    with pytest.raises(SystemExit, match="Close its terminal window, then try again"):
        cli.main()
    claim = Claim(tmp_path)
    assert claim.take()
    claim.release()


def test_a_taken_port_gives_another_one() -> None:
    first = open_listener(0)
    port = first.getsockname()[1]
    second = open_listener(port)
    assert second.getsockname()[1] != port
    first.close()
    second.close()


def test_two_starts_at_once_give_one_app(tmp_path: Path) -> None:
    data = tmp_path / "my data (one)"
    starts = [app(data, "--port", "0") for _ in range(3)]
    try:
        assert wait_for(data, 60)
        end = time.monotonic() + 60
        while sum(s.poll() is None for s in starts) > 1 and time.monotonic() < end:
            time.sleep(0.1)
        left = [s for s in starts if s.poll() is None]
        assert len(left) == 1
        for ended in starts:
            if ended not in left:
                assert ended.returncode == 0
                assert "already running at http://127.0.0.1:" in ended.communicate()[0]
    finally:
        quit_all(data, *starts)


def test_two_data_folders_are_two_apps_and_a_terminal_run_never_stops_alone(tmp_path: Path) -> None:
    one, two = tmp_path / "one", tmp_path / "two"
    running = [app(one, "--port", "0"), app(two, "--port", "0")]
    try:
        first, second = wait_for(one, 60), wait_for(two, 60)
        assert first and second and first.port != second.port
        assert not first.launched
        assert instance._ask(first.port, "GET", "/api/status", 5)["stops_after_seconds"] is None
    finally:
        quit_all(one, running[0])
        quit_all(two, running[1])


def test_the_build_stamp_follows_content(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    package = tmp_path / "backend" / "modular_resume"
    (package / "web").mkdir(parents=True)
    (package / "a.py").write_text("1")
    monkeypatch.setattr(instance, "PACKAGE", package)
    monkeypatch.setattr(instance, "ROOT", tmp_path)
    before = instance.build_stamp()
    (package / "web" / "index.html").write_text("built")
    os.utime(package / "a.py", (1, 1))
    assert instance.build_stamp() == before
    (package / "a.py").write_text("2")
    assert instance.build_stamp() != before


def test_the_data_folder_is_the_one_platformdirs_names(monkeypatch: pytest.MonkeyPatch) -> None:
    import platformdirs

    monkeypatch.delenv(instance.DATA_DIR_VARIABLE, raising=False)
    named = platformdirs.user_data_dir("modular-resume", appauthor=False)
    assert instance.default_data_dir() == Path(named)
    monkeypatch.setenv(instance.DATA_DIR_VARIABLE, "elsewhere")
    assert instance.default_data_dir() == Path("elsewhere")


def test_the_record_holds_nothing_private(tmp_path: Path) -> None:
    write_record(tmp_path, Running("id", 1, "b", True))
    assert set(json.loads((tmp_path / "running.json").read_text())) == {"id", "port", "build", "launched"}  # fmt: skip
