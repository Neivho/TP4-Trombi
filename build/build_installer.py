from pathlib import Path
import os
import subprocess
import tomllib


PROJECT_DIR = Path(__file__).resolve().parents[1]
INSTALLER_SCRIPT = PROJECT_DIR / "build" / "installer.iss"


def find_compiler() -> Path:
    candidates = [
        Path(os.environ.get("LOCALAPPDATA", ""))
        / "Programs"
        / "Inno Setup 6"
        / "ISCC.exe",
        Path(os.environ.get("ProgramFiles", "C:\\Program Files"))
        / "Inno Setup 6"
        / "ISCC.exe",
        Path(os.environ.get("ProgramFiles(x86)", "C:\\Program Files (x86)"))
        / "Inno Setup 6"
        / "ISCC.exe",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise FileNotFoundError("Le compilateur Inno Setup (ISCC.exe) est introuvable.")


def main() -> None:
    with (PROJECT_DIR / "pyproject.toml").open("rb") as file:
        version = str(tomllib.load(file)["project"]["version"])

    subprocess.run(
        [
            str(find_compiler()),
            f"/DAppVersion={version}",
            str(INSTALLER_SCRIPT),
        ],
        cwd=PROJECT_DIR,
        check=True,
    )


if __name__ == "__main__":
    main()
