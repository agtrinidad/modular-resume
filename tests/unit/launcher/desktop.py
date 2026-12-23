"""Watches processes and windows on Windows, to prove what a double-click shows."""

import ctypes
import os
import subprocess
import threading
import time
from contextlib import suppress
from ctypes import wintypes
from pathlib import Path

CONSOLES = {"ConsoleWindowClass", "CASCADIA_HOSTING_WINDOW_CLASS"}
user32 = ctypes.WinDLL("user32")
kernel32 = ctypes.WinDLL("kernel32")
EACH = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = [EACH, wintypes.LPARAM]
user32.EnumChildWindows.argtypes = [wintypes.HWND, EACH, wintypes.LPARAM]
user32.SendMessageTimeoutW.argtypes = [
    wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
    wintypes.UINT, wintypes.UINT, ctypes.c_void_p,
]  # fmt: skip
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]


class ProcessEntry(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", wintypes.LONG),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", wintypes.WCHAR * 260),
    ]


def processes() -> list[tuple[int, int, str]]:
    """(id, parent id, name) of everything running."""
    snapshot = kernel32.CreateToolhelp32Snapshot(2, 0)
    entry = ProcessEntry()
    entry.dwSize = ctypes.sizeof(entry)
    found = []
    more = kernel32.Process32FirstW(wintypes.HANDLE(snapshot), ctypes.byref(entry))
    while more:
        found.append((entry.th32ProcessID, entry.th32ParentProcessID, entry.szExeFile))
        more = kernel32.Process32NextW(wintypes.HANDLE(snapshot), ctypes.byref(entry))
    kernel32.CloseHandle(snapshot)
    return found


def text_of(window: int) -> str:
    text = ctypes.create_unicode_buffer(1024)
    wm_gettext = 0x000D
    user32.SendMessageTimeoutW(
        window, wm_gettext, 1024, ctypes.cast(text, ctypes.c_void_p).value, 2, 500, None
    )
    return text.value


def visible_windows() -> list[tuple[int, int, str]]:
    """(window, process id, class)"""
    found: list[tuple[int, int, str]] = []

    def each(window: int, _: int) -> bool:
        if user32.IsWindowVisible(window):
            process = wintypes.DWORD()
            user32.GetWindowThreadProcessId(window, ctypes.byref(process))
            name = ctypes.create_unicode_buffer(256)
            user32.GetClassNameW(window, name, 256)
            found.append((window, process.value, name.value))
        return True

    user32.EnumWindows(EACH(each), 0)
    return found


def children(window: int) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []

    def each(child: int, _: int) -> bool:
        if user32.IsWindowVisible(child) and (text := text_of(child)):
            found.append((child, text))
        return True

    user32.EnumChildWindows(window, EACH(each), 0)
    return found


class Double:
    """One double-click on the program, with every window of its process tree recorded."""

    def __init__(self, program: Path, environment: dict[str, str]) -> None:
        self.before = {w for w, _, kind in visible_windows() if kind in CONSOLES}
        self.process = subprocess.Popen(
            [str(program)], env={**os.environ, **environment}, cwd=program.parent
        )
        self.family: dict[int, str] = {self.process.pid: program.name}
        self.texts: list[str] = []
        self.foreign: list[str] = []
        self._watching = True
        self._thread = threading.Thread(target=self._watch, daemon=True)
        self._thread.start()

    def _watch(self) -> None:
        while self._watching:
            for pid, parent, name in processes():
                if parent in self.family and pid not in self.family:
                    self.family[pid] = name
            for window, pid, kind in visible_windows():
                if pid == self.process.pid:
                    for _, text in children(window):
                        if text not in self.texts:
                            self.texts.append(text)
                elif pid in self.family or (kind in CONSOLES and window not in self.before):
                    seen = f"{self.family.get(pid, pid)}: {kind}"
                    if seen not in self.foreign:
                        self.foreign.append(seen)
            time.sleep(0.01)

    def wait(self, seconds: float) -> int:
        return self.process.wait(seconds)

    def wait_for_text(self, wanted: str, seconds: float) -> None:
        end = time.monotonic() + seconds
        while not any(wanted in text for text in self.texts):
            assert time.monotonic() < end, f"{wanted!r} was not shown, only {self.texts}"
            time.sleep(0.05)

    def _window(self) -> int:
        return next(w for w, pid, _ in visible_windows() if pid == self.process.pid)

    def close(self) -> None:
        wm_close = 0x0010
        with suppress(StopIteration):
            user32.PostMessageW(self._window(), wm_close, 0, 0)

    def finish(self) -> None:
        self._watching = False
        self._thread.join()
        if self.process.poll() is None:
            self.process.kill()
