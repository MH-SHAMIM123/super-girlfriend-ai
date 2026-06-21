#!/usr/bin/env python3
"""Step 1 pre-flight: Python version, layout, SQLite memory, optional deps."""

from __future__ import annotations

import importlib.util
import os
import sys
import tempfile
from pathlib import Path


def _repo_root() -> Path:
    return Path(__file__).resolve().parent


def verify_python_version(errors: list[str]) -> None:
    if sys.version_info < (3, 10):
        errors.append("Python 3.10+ required")


def verify_file_layout(errors: list[str], warnings: list[str]) -> None:
    root = _repo_root()
    required = [
        "requirements.txt",
        "setup.bat",
        "setup.sh",
        "verify.py",
        "girlfriend/__init__.py",
        "girlfriend/core/__init__.py",
        "girlfriend/core/memory_system.py",
        ".env.example",
        ".gitignore",
        "SYSTEM_SUMMARY.md",
    ]
    for rel in required:
        p = root / rel
        if p.exists():
            print(f"OK  {rel}")
        else:
            errors.append(f"Missing file: {rel}")

    future_core = [
        "girlfriend/main.py",
        "girlfriend/__main__.py",
        "girlfriend/core/voice_engine.py",
        "girlfriend/ui/main_window.py",
    ]
    for rel in future_core:
        if not (root / rel).exists():
            warnings.append(f"Not generated yet (Step 2+): {rel}")


def verify_syntax(errors: list[str]) -> None:
    import py_compile

    root = _repo_root()
    for path in root.rglob("*.py"):
        if ".venv" in path.parts or "__pycache__" in path.parts:
            continue
        try:
            py_compile.compile(str(path), doraise=True)
        except py_compile.PyCompileError as exc:
            errors.append(f"Syntax error in {path}: {exc}")


def verify_memory_system(errors: list[str]) -> None:
    root = _repo_root()
    sys.path.insert(0, str(root))
    os.environ.setdefault("DEFAULT_USER_NAME", "Shamim")
    try:
        from girlfriend.core.memory_system import MemorySystem
    except ImportError as exc:
        errors.append(f"Cannot import MemorySystem: {exc}")
        return

    tmp = Path(tempfile.mkdtemp(prefix="sgf_mem_"))
    db = tmp / "test_memory.db"
    try:
        mem = MemorySystem(db_path=db)
        report = mem.healthcheck()
        if not report.get("ok"):
            errors.append(f"Memory healthcheck failed: {report}")
        else:
            print(f"OK  SQLite memory ({report.get('primary_user')}) @ {report.get('db_path')}")
        prof = mem.get_primary_profile()
        if not prof or (prof.name or "").strip().lower() != "shamim":
            errors.append("Expected default profile name Shamim after bootstrap")
    except Exception as exc:  # noqa: BLE001 — verification harness
        errors.append(f"MemorySystem runtime error: {exc}")
    finally:
        sys.path.remove(str(root))


def verify_optional_modules(warnings: list[str]) -> None:
    """Full app deps; warn only so Step 1 passes without full pip install."""
    optional = [
        "PyQt6",
        "speech_recognition",
        "pyqtgraph",
        "sounddevice",
        "pyttsx3",
        "pyautogui",
        "keyboard",
        "psutil",
        "google.generativeai",
        "openai",
        "anthropic",
        "chromadb",
        "dotenv",
        "cv2",
        "pywhatkit",
        "PIL",
        "pydantic",
        "sqlalchemy",
    ]
    for name in optional:
        spec = importlib.util.find_spec(name.replace("-", "_"))
        if spec is None:
            warnings.append(f"Optional dependency not installed yet: {name}")
        else:
            print(f"OK  import {name}")


def verify_security_module(errors: list[str]) -> None:
    root = _repo_root()
    sys.path.insert(0, str(root))
    try:
        from girlfriend.core.security import ProcessRateLimiter, SecurityManager

        assert SecurityManager.get_env("___SGF_VERIFY_NONEXISTENT___", default="x") == "x"
        lim = ProcessRateLimiter(2, 60.0)
        assert lim.allow() and lim.allow() and not lim.allow()
        print("OK  girlfriend.core.security (SecurityManager + ProcessRateLimiter)")
    except Exception as exc:  # noqa: BLE001
        errors.append(f"Security module: {exc}")
    finally:
        if str(root) in sys.path:
            sys.path.remove(str(root))


def verify_all() -> bool:
    errors: list[str] = []
    warnings: list[str] = []

    print("=== Super Girlfriend — verify.py (Step 1 scope) ===\n")
    verify_python_version(errors)
    verify_file_layout(errors, warnings)
    if not errors:
        verify_syntax(errors)
    if not errors:
        verify_memory_system(errors)
    if not errors:
        verify_security_module(errors)
    verify_optional_modules(warnings)

    if warnings:
        print("\nWarnings:")
        for w in warnings:
            print(f"  - {w}")

    if errors:
        print("\nERRORS:")
        for e in errors:
            print(f"  - {e}")
        return False

    print("\nAll Step 1 verifications passed.")
    print("ALL VERIFICATIONS PASSED!")
    print("Install full dependencies with setup.bat / setup.sh, then continue Step 2.")
    return True


if __name__ == "__main__":
    ok = verify_all()
    sys.exit(0 if ok else 1)
