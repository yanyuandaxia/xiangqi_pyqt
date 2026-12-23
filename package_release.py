"""Verify one native build and package it with the applicable licenses."""

import os
from pathlib import Path
import re
import struct
import subprocess
import tarfile
import zipfile

from xiangqi_pyqt.resource_path import get_platform_target


def verify_architecture(path, target):
    system, arch = target.split("-")
    with path.open("rb") as file:
        header = file.read(4096)
        if system == "windows":
            offset = struct.unpack_from("<I", header, 0x3C)[0]
            file.seek(offset)
            signature, machine = struct.unpack("<4sH", file.read(6))
            valid = signature == b"PE\0\0" and machine == {"x64": 0x8664, "arm64": 0xAA64}[arch]
        elif system == "linux":
            machine = struct.unpack_from("<H", header, 18)[0]
            valid = header[:6] == b"\x7fELF\x02\x01" and machine == {"x64": 62, "arm64": 183}[arch]
        else:
            slices = subprocess.check_output(["lipo", "-archs", path], text=True).split()
            valid = {"x64": "x86_64", "arm64": "arm64"}[arch] in slices
        if not valid:
            raise ValueError(f"{path} does not support {target}")


def main():
    target = os.environ["XIANGQI_TARGET"]
    version = os.environ["XIANGQI_VERSION"]
    if target != get_platform_target() or not re.fullmatch(r"\d+\.\d+\.\d+(?:\.dev\d+)?", version):
        raise ValueError(f"Unexpected target/version: {target} {version}")
    suffix = ".exe" if target.startswith("windows-") else ""
    binary = Path("dist") / f"xiangqi-pyqt-{target}{suffix}"
    engines = Path("build/engines")
    verify_architecture(binary, target)
    verify_architecture(engines / target / f"pikafish{suffix}", target)
    subprocess.run([binary.resolve(), "--smoke-test"], check=True, timeout=90)

    output = Path("release")
    output.mkdir(exist_ok=True)
    name = output / f"xiangqi-pyqt-{version}-{target}"
    files = [binary, Path("LICENSE"), engines / "Copying.txt", engines / "NNUE-License.md", Path("README.md")]
    if suffix:
        with zipfile.ZipFile(f"{name}.zip", "w", zipfile.ZIP_DEFLATED) as archive:
            for path in files:
                archive.write(path, path.name)
    else:
        # WSL mounts may mark even text files as world-writable executables.
        def release_metadata(item):
            item.uid = item.gid = 0
            item.uname = item.gname = ""
            item.mode = 0o755 if item.name == binary.name else 0o644
            return item

        with tarfile.open(f"{name}.tar.gz", "w:gz") as archive:
            for path in files:
                archive.add(path, path.name, recursive=False, filter=release_metadata)


if __name__ == "__main__":
    main()
