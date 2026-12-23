"""Bundle the pinned Pikafish payload with Hatch's PEP 517 builds."""

import hashlib
import os
from pathlib import Path

from hatchling.builders.hooks.plugin.interface import BuildHookInterface
from packaging.tags import sys_tags


# Pikafish is a standalone executable. Its platform matters, but it has no
# dependency on the Python interpreter's ABI.
PLATFORMS = {
    "windows-x64": "win_amd64",
    "windows-arm64": "win_arm64",
    "linux-x64": "manylinux_2_38_x86_64",
    "linux-arm64": "manylinux_2_39_aarch64",
    "macos-x64": "macosx_10_15_x86_64",
    "macos-arm64": "macosx_11_0_arm64",
}
NNUE_SHA256 = "7d13d73569a9b571ba0eb20cf1596247bc2a42738967e61afef6482b231e900e"


def wheel_target():
    target = os.environ.get("XIANGQI_TARGET")
    if not target:
        supported = {tag.platform for tag in sys_tags()}
        target = next((key for key, tag in PLATFORMS.items() if tag in supported), None)
    if target not in PLATFORMS:
        raise RuntimeError("No compatible Pikafish binary for this platform")
    return target


class PikafishBuildHook(BuildHookInterface):
    def initialize(self, version, build_data):
        if version == "editable":
            return

        root = Path(self.root)
        # An sdist is self-contained. Never fetch executables at install time.
        assets = root / "engines"
        if not assets.is_dir():
            assets = root / "build" / "engines"

        if self.target_name == "sdist":
            targets = list(PLATFORMS)
            prefix = "engines"
        elif self.target_name == "wheel":
            target = wheel_target()
            targets = [target]
            prefix = "xiangqi_pyqt/engine"
            build_data["tag"] = f"py3-none-{PLATFORMS[target]}"
            build_data["pure_python"] = False
        else:
            return

        def include(source, destination):
            if not source.is_file() or not source.stat().st_size:
                raise RuntimeError(f"Missing {source}. Prepare the engine assets before building.")
            build_data["force_include"][str(source)] = f"{prefix}/{destination}"

        for name in ("pikafish.nnue", "Copying.txt", "NNUE-License.md"):
            include(assets / name, name)
        if hashlib.sha256((assets / "pikafish.nnue").read_bytes()).hexdigest() != NNUE_SHA256:
            raise RuntimeError("Expected the Pikafish 2026-09-06 network")

        for target in targets:
            name = "pikafish.exe" if target.startswith("windows-") else "pikafish"
            binary = assets / target / name
            include(binary, f"{target}/{name}" if self.target_name == "sdist" else name)
            if name == "pikafish" and os.name != "nt" and not os.access(binary, os.X_OK):
                raise RuntimeError(f"Missing execute permission on {binary}")
