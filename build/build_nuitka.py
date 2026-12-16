from pathlib import Path
import subprocess
import sys


PROJECT_DIR = Path(__file__).resolve().parents[1]
CASCADE_FILE = PROJECT_DIR / "assets" / "haarcascade_frontalface_default.xml"
PYPROJECT_FILE = PROJECT_DIR / "pyproject.toml"

subprocess.run(
    [
        sys.executable,
        "-m",
        "nuitka",
        "--jobs=8",
        "--standalone",
        "--remove-output",
        "--enable-plugin=pyqt6",
        "--windows-console-mode=disable",
        f"--include-data-files={CASCADE_FILE}=haarcascade_frontalface_default.xml",
        f"--include-data-files={PYPROJECT_FILE}=pyproject.toml",
        "--output-dir=dist",
        "--output-filename=trombinoscope.exe",
        "main.py",
    ],
    cwd=PROJECT_DIR,
    check=True,
)
