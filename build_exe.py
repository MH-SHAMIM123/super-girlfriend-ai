"""
Build a distributable desktop bundle with PyInstaller.

Usage (repository root)::

    pip install -r requirements.txt
    python build_exe.py

Produces ``dist/SuperGirlfriend/`` (onedir) with the companion UI, QSS, bundled
assets, and optional ``.env``. At runtime, frozen installs write SQLite and JSON
to the per-user data path (see ``build_instructions.txt``), not inside the
read-only bundle.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def _sep() -> str:
    return ";" if sys.platform.startswith("win") else ":"


def _add_data_pair(src: Path, dest_parent: str) -> list[str]:
    """Return ``--add-data`` argv fragment; ``src`` is always passed as an absolute path."""
    if not src.exists():
        return []
    sep = _sep()
    return ["--add-data", f"{src.resolve()}{sep}{dest_parent}"]


def main() -> int:
    os.chdir(ROOT)

    dist_dir = ROOT / "dist"
    build_dir = ROOT / "build"
    for folder in (dist_dir, build_dir):
        if folder.is_dir():
            shutil.rmtree(folder)

    data_args: list[str] = []
    for rel, dest in (
        ("girlfriend/ui/styles.qss", "girlfriend/ui"),
        ("girlfriend/ui/themes/cyberpunk_glass", "girlfriend/ui/themes/cyberpunk_glass"),
        ("girlfriend/ui/assets/girl_sprites", "girlfriend/ui/assets/girl_sprites"),
        ("girlfriend/data", "girlfriend/data"),
    ):
        data_args.extend(_add_data_pair(ROOT / rel, dest))

    env_file = ROOT / ".env"
    if env_file.is_file():
        data_args.extend(_add_data_pair(env_file, "."))
    else:
        example = ROOT / ".env.example"
        if example.is_file():
            data_args.extend(_add_data_pair(example, "."))

    hidden_imports = [
        "pyttsx3",
        "pyttsx3.drivers",
        "pyttsx3.drivers.sapi5",
        "pyttsx3.drivers.nsss",
        "pyttsx3.drivers.espeak",
        "PyQt6",
        "PyQt6.QtCore",
        "PyQt6.QtGui",
        "PyQt6.QtWidgets",
        "speech_recognition",
        "google.generativeai",
        "google.api_core",
        "google.auth",
        "google.auth.transport.requests",
        "PIL",
        "PIL.Image",
        "cv2",
        "pywhatkit",
        "pywhatkit.core",
        "pydantic",
        "girlfriend.services.orchestration_service",
        "girlfriend.services.event_bus",
        "girlfriend.services.events",
        "sqlalchemy",
        "sqlalchemy.orm",
        "sqlalchemy.dialects.sqlite",
        "girlfriend.core.models",
        "girlfriend.core.security",
    ]

    hi_args: list[str] = []
    for mod in hidden_imports:
        hi_args.extend(["--hiddenimport", mod])

    excludes = [
        "tkinter",
        "matplotlib",
        "numpy.tests",
        "pytest",
        "IPython",
        "jupyter",
    ]
    ex_args: list[str] = []
    for name in excludes:
        ex_args.extend(["--exclude-module", name])

    want_clean = os.environ.get("SGF_PYI_CLEAN", "1").strip().lower() in {"1", "true", "yes"}
    clean_args: list[str] = ["--clean"] if want_clean else []

    entry = (ROOT / "girlfriend" / "main.py").resolve()

    cmd: list[str] = [
        sys.executable,
        "-m",
        "PyInstaller",
        *clean_args,
        str(entry),
        "--name",
        "SuperGirlfriend",
        "--onedir",
        "--noconfirm",
        "--noupx",
        "--log-level",
        "WARN",
        *ex_args,
        *data_args,
        *hi_args,
    ]

    print("Running:", " ".join(cmd))
    sys.stdout.flush()
    proc = subprocess.run(cmd, cwd=str(ROOT))
    if proc.returncode != 0:
        print("PyInstaller failed.", file=sys.stderr)
        return int(proc.returncode)
    print("Build complete: dist/SuperGirlfriend/SuperGirlfriend.exe (Windows onedir)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
