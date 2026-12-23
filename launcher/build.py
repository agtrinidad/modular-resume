"""Compiles "Modular Resume.exe" with the C# compiler that is part of Windows."""

import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TARGET = HERE.parent / "Modular Resume.exe"
SOURCES = ("Launcher.cs", "app.manifest", "app.ico")
COMPILER = Path(r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe")


def source_stamp() -> str:
    """Stored in the program, so a test can tell when it is older than its source."""
    digest = hashlib.sha256()
    for name in SOURCES:
        data = (HERE / name).read_bytes()
        digest.update(data if name.endswith(".ico") else data.replace(b"\r\n", b"\n"))
    return digest.hexdigest()


def main() -> None:
    if not COMPILER.is_file():
        sys.exit(f"The compiler was not found: {COMPILER}")
    with tempfile.TemporaryDirectory() as folder:
        about = Path(folder) / "About.cs"
        about.write_text(
            "using System.Reflection;\n"
            '[assembly: AssemblyTitle("Modular Resume")]\n'
            '[assembly: AssemblyProduct("Modular Resume")]\n'
            '[assembly: AssemblyVersion("1.0.0.0")]\n'
            f'[assembly: AssemblyInformationalVersion("{source_stamp()}")]\n',
            encoding="utf-8",
        )
        command = [
            str(COMPILER),
            "/nologo",
            "/target:winexe",
            "/platform:anycpu",
            "/optimize+",
            "/warn:4",
            "/warnaserror+",
            f"/out:{TARGET}",
            f"/win32icon:{HERE / 'app.ico'}",
            f"/win32manifest:{HERE / 'app.manifest'}",
            "/reference:System.dll,System.Core.dll,System.Drawing.dll,System.Windows.Forms.dll",
            str(HERE / "Launcher.cs"),
            str(about),
        ]
        if subprocess.run(command).returncode:  # noqa: S603
            sys.exit("The program was not built")
    print(f"{TARGET} ({TARGET.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
