# The Windows program

`Modular Resume.exe` is compiled from `Launcher.cs` with the C# compiler that is part of Windows (C# 5). It does only what must work before Python exists: find the app folder, run `uv sync` the first time, show one small window. It then runs `backend/modular_resume/launch.py`, which does everything else, so an app update rarely needs a new program.

```sh
uv run python scripts/make_icon.py   # only after changing icon/ResumeSubmission.svg
uv run python launcher/build.py
```

Commit the program with its source. A test compares the two through a hash stored inside it.

## How the parts talk

`launch.py` prints one line per event, with fields separated by tabs. The list is at the top of that file. `setup` and `repair` ask the program to run uv, because Python cannot replace the environment it runs from. The program passes only constant arguments. Folders travel as working directories and environment variables.

`backend/modular_resume/instance.py` keeps one app per data folder: an operating system lock says whether the folder is in use, and `running.json` says where the app answers. `api/lifecycle.py` counts open tabs and stops the app, and `frontend/src/app/presence.ts` is the browser's half.

## Updates that fail

- New screens are built in `web.new` and swapped in once complete. `web/source-hash.txt` names the source they came from. A build made by hand has no such file and is replaced once.
- A running older copy is stopped only after the new screens are built and the new packages have loaded in a throwaway environment, `.venv/trial`. Otherwise it stays open and the next double-click tries again.
- If `uv sync` still fails, the program passes `--setup-failed`, and `launch.py` starts with the packages that are there.
- The program and everything it starts share a Windows job, which ends with the window. It lets go of the job once the app answers.

## Environment variables

| Name | Effect |
|---|---|
| `MODULAR_RESUME_DATA_DIR` | Library folder. Always set it in tests |
| `MODULAR_RESUME_LAUNCHER_DIR` | Where the program keeps the app folder's address and `setup.log` (default `%LOCALAPPDATA%\modular-resume-launcher`) |
| `MODULAR_RESUME_IDLE_SECONDS` | Wait after the last tab closes (default 600) |
| `MODULAR_RESUME_NO_BROWSER` | Any value: do not open the browser |

The app's own log is `app.log` in the data folder. It is limited in size and leaves out the messages of errors, which can quote a resume.
