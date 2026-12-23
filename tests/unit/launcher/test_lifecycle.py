"""When the app may stop: never in use, never mid-request, and not because the computer slept."""

import http.client
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from modular_resume.api import cli
from modular_resume.api.app import create_app
from modular_resume.api.lifecycle import Lifecycle
from modular_resume.instance import Claim, ask_to_quit, find, wait_for


class Clock:
    now = 0.0

    def __call__(self) -> float:
        return self.now


def ticks(lifecycle: Lifecycle, clock: Clock, seconds: float) -> bool:
    for _ in range(round(seconds * 10)):
        clock.now += 0.1
        if lifecycle.tick():
            return True
    return False


def test_it_stops_after_the_wait_even_if_no_tab_ever_came() -> None:
    clock = Clock()
    lifecycle = Lifecycle(idle_seconds=600, clock=clock)
    assert not ticks(lifecycle, clock, 599)
    assert ticks(lifecycle, clock, 2)


def test_a_tab_or_a_request_starts_the_wait_again() -> None:
    clock = Clock()
    lifecycle = Lifecycle(idle_seconds=600, clock=clock)
    ticks(lifecycle, clock, 500)
    lifecycle.tabs = 1
    assert not ticks(lifecycle, clock, 5000)
    lifecycle.tabs = 0
    assert not ticks(lifecycle, clock, 500)
    lifecycle.requests = 1
    assert not ticks(lifecycle, clock, 5000)
    lifecycle.requests = 0
    assert not ticks(lifecycle, clock, 599)
    assert ticks(lifecycle, clock, 2)


def test_sleep_does_not_count() -> None:
    clock = Clock()
    lifecycle = Lifecycle(idle_seconds=600, clock=clock)
    ticks(lifecycle, clock, 300)
    clock.now += 8 * 3600
    assert not lifecycle.tick()
    assert not ticks(lifecycle, clock, 290)
    assert ticks(lifecycle, clock, 10)


def test_without_a_limit_it_never_stops_alone() -> None:
    clock = Clock()
    assert not ticks(Lifecycle(clock=clock), clock, 5000)


@pytest.mark.parametrize("path", ["/api/quit", "/api/presence"])
@pytest.mark.parametrize("origin", ["https://example.com", "null", "http://127.0.0.1:1"])
def test_other_websites_cannot_quit_or_hold_the_app(path: str, origin: str) -> None:
    lifecycle = Lifecycle()
    client = TestClient(create_app(lifecycle=lifecycle))
    assert client.post(path, headers={"Origin": origin}).status_code == 403
    assert client.post(path, headers={"Host": "example.com"}).status_code == 403
    assert client.get(path).status_code in (404, 405)
    assert not lifecycle.stopping
    assert client.post("/api/quit").status_code == 204
    assert lifecycle.stopping


class RealServer:
    """The app on a real port in a thread, with a slow route added."""

    def __init__(self, data_dir: Path, idle: float, monkeypatch: pytest.MonkeyPatch) -> None:
        self.finished: list[str] = []
        real = cli.create_app

        def with_slow_route(*args: object) -> object:
            app = real(*args)  # type: ignore[arg-type]

            @app.get("/api/slow")
            def slow() -> str:
                time.sleep(3)
                self.finished.append("slow")
                return "finished"

            # Before the catch-all that serves the interface.
            app.router.routes.insert(0, app.router.routes.pop())
            return app

        monkeypatch.setattr(cli, "create_app", with_slow_route)
        claim = Claim(data_dir)
        assert claim.take()

        def run() -> None:
            cli.serve(claim, cli.open_listener(0), launched=True, idle_seconds=idle)
            claim.release()

        self.thread = threading.Thread(target=run)
        self.thread.start()
        running = wait_for(data_dir, 60)
        assert running
        self.running = running

    def request(self, method: str, path: str) -> http.client.HTTPConnection:
        connection = http.client.HTTPConnection("127.0.0.1", self.running.port, timeout=20)
        connection.request(method, path)
        return connection

    def stops_within(self, seconds: float) -> bool:
        self.thread.join(seconds)
        return not self.thread.is_alive()


def test_open_tabs_keep_it_running_and_the_last_one_ends_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    server = RealServer(tmp_path, 1.5, monkeypatch)
    tabs = [server.request("POST", "/api/presence") for _ in range(2)]
    answers = [tab.getresponse() for tab in tabs]
    assert all(a.getheader("X-App-Build") == server.running.build for a in answers)
    assert not server.stops_within(3)
    answers[0].close()
    tabs[0].close()
    assert not server.stops_within(3)
    # Reopening in time cancels the wait.
    answers[1].close()
    tabs[1].close()
    assert not server.stops_within(0.7)
    again = server.request("POST", "/api/presence")
    answer = again.getresponse()
    assert not server.stops_within(3)
    answer.close()
    again.close()
    assert server.stops_within(6)
    assert find(tmp_path) is None


def test_idle_and_quit_wait_for_a_request_under_way(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    server = RealServer(tmp_path, 1, monkeypatch)
    slow = server.request("GET", "/api/slow")
    time.sleep(1.5)
    assert server.thread.is_alive()
    assert not server.finished
    ask_to_quit(server.running)
    assert slow.getresponse().read() == b'"finished"'
    assert server.stops_within(6)


def test_quit_does_not_wait_for_open_tabs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    server = RealServer(tmp_path, 60, monkeypatch)
    tab = server.request("POST", "/api/presence")
    answer = tab.getresponse()
    ask_to_quit(server.running)
    assert answer.read() == b"\n"
    assert server.stops_within(5)
