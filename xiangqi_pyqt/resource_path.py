#!/usr/bin/env python3
"""Locate package data, user settings and a compatible Pikafish engine."""

from __future__ import annotations

import os
import platform
import shutil
import sys
from pathlib import Path

from qtpy.QtCore import QStandardPaths


def is_bundled() -> bool:
    return getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS")


def get_base_path() -> str:
    return sys._MEIPASS if is_bundled() else str(Path(__file__).resolve().parent)


def get_resource_path(relative_path: str) -> str:
    return str(Path(get_base_path()) / relative_path)


def _engine_root() -> Path | None:
    """Never scan a wheel's site-packages directory for executables."""
    base = Path(get_base_path())
    if is_bundled():
        return base
    root = base.parent if base.name == "xiangqi_pyqt" else base
    if (root / "xiangqi.spec").is_file() and (root / "main.py").is_file():
        return root
    return None


def get_user_data_path() -> str:
    """Initial location for the user's save/open dialogs."""
    return QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation) or str(Path.home())


def get_settings_path(for_read: bool = False) -> str:
    config = QStandardPaths.writableLocation(QStandardPaths.GenericConfigLocation)
    directory = (Path(config) if config else Path.home() / ".config") / "xiangqi-pyqt"
    path = directory / "settings.json"
    if for_read:
        if not path.exists() and not is_bundled():
            root = _engine_root()
            if root and (root / "settings.json").is_file():
                return str(root / "settings.json")
    else:
        directory.mkdir(parents=True, exist_ok=True)
    return str(path)


def get_platform_target() -> str:
    """Use the same artifact names during installation, build and execution."""
    system = {"win32": "windows", "linux": "linux", "darwin": "macos"}.get(sys.platform)
    arch = {
        "amd64": "x64", "x86_64": "x64", "x64": "x64",
        "arm64": "arm64", "aarch64": "arm64",
    }.get(platform.machine().lower())
    if not system or not arch or sys.maxsize <= 2**32:
        return ""
    return f"{system}-{arch}"


def _supports_avx2() -> bool:
    try:
        if sys.platform == "win32":
            import ctypes
            return bool(ctypes.windll.kernel32.IsProcessorFeaturePresent(40))  # PF_AVX2_INSTRUCTIONS_AVAILABLE
        if sys.platform == "linux":
            with open("/proc/cpuinfo", encoding="ascii", errors="ignore") as cpuinfo:
                flags = ["avx2" in line.split() for line in cpuinfo if line.startswith("flags")]
            return bool(flags) and all(flags)
    except (AttributeError, OSError):
        pass
    return False


def local_engine_candidates(root: Path):
    """Yield build inputs in priority order. Never package an engine from PATH."""
    target = get_platform_target()
    if not target:
        return
    name = "pikafish.exe" if sys.platform == "win32" else "pikafish"
    yield root / "build" / "engines" / target / name
    yield root / name

    if target == "macos-arm64":
        folder, legacy = "MacOS", "pikafish-apple-silicon"
    elif target in ("windows-x64", "linux-x64") and _supports_avx2():
        folder = "Windows" if sys.platform == "win32" else "Linux"
        legacy = "pikafish-avx2.exe" if sys.platform == "win32" else "pikafish-avx2"
    else:
        return
    yield root / legacy if is_bundled() else root / folder / legacy


def get_default_engine_path() -> str:
    # pip has already selected a platform-specific wheel. Keep the engine
    # beside its NNUE so neither the cwd nor another installation can mix them.
    directory = Path(get_base_path()) / "engine"
    engine = directory / ("pikafish.exe" if sys.platform == "win32" else "pikafish")
    if engine.is_file() and (directory / "pikafish.nnue").is_file() and os.access(engine, os.X_OK):
        return str(engine)

    root = _engine_root()
    if root:
        for engine in local_engine_candidates(root):
            if not engine.is_file():
                continue
            # The original macOS checkout lacks an executable bit.
            if (not is_bundled() and engine == root / "MacOS" / "pikafish-apple-silicon"
                    and not engine.is_symlink() and not os.access(engine, os.X_OK)):
                try:
                    engine.chmod(engine.stat().st_mode | 0o100)
                except OSError:
                    continue
            if os.access(engine, os.X_OK):
                return str(engine)

    # Skip relative results from a working directory outside the project.
    found = shutil.which("pikafish")
    return found if found and os.path.isabs(found) else ""


def get_engine_path(path: str) -> str:
    """Prefer an explicit engine even when the application is frozen."""
    if path:
        engine = Path(path).expanduser()
        root = _engine_root()
        if not engine.is_absolute() and root:
            engine = root / engine
        if engine.is_absolute() and engine.is_file():
            # Old settings may contain a CPU-specific executable from another PC.
            if root and engine.name in ("pikafish-avx2", "pikafish-avx2.exe", "pikafish-apple-silicon"):
                if engine.parent.parent == root and engine not in local_engine_candidates(root):
                    return get_default_engine_path()
            return str(engine)
    return get_default_engine_path()


def get_engine_working_directory(path: str) -> str:
    """Resolve the engine's default relative pikafish.nnue lookup."""
    directory = Path(path).absolute().parent
    if (directory / "pikafish.nnue").is_file():
        return str(directory)
    root = _engine_root()
    if root:
        staged = root / "build" / "engines"
        if directory.parent == staged:
            return str(staged)
        if (root / "pikafish.nnue").is_file():
            return str(root)
    return str(directory)
