"""Stage the pinned Pikafish release for packaging. Requires 7-Zip or bsdtar."""

import hashlib
from pathlib import Path
import shutil
import subprocess
from urllib.request import urlopen


VERSION = "2026-09-06"
ARCHIVE = f"Pikafish.{VERSION}.7z"
URL = f"https://github.com/official-pikafish/Pikafish/releases/download/Pikafish-{VERSION}/{ARCHIVE}"
SHA256 = "41952bbfe2520faceb5902c69e6ab4845cc999841d2b49a95cc1be7867a25e5b"
BUILD = Path(__file__).resolve().parent / "build"

# Use the upstream macOS binary only on Apple Silicon. Its Intel dispatcher
# looks in __DATA for initializers placed in __DATA_CONST. The workflow builds
# Intel macOS, Windows ARM64 and Linux ARM64 from the same pinned revision.
FILES = {
    "Pikafish-Windows-x86-64-universal.exe": ("windows-x64/pikafish.exe",),
    "Pikafish-Linux-x86-64-universal": ("linux-x64/pikafish",),
    "Pikafish-MacOS-universal": ("macos-arm64/pikafish",),
    "pikafish.nnue": ("pikafish.nnue",),
    "Copying.txt": ("Copying.txt",),
    "NNUE-License.md": ("NNUE-License.md",),
}


def get_archive():
    archive = BUILD / ARCHIVE
    if archive.is_file():
        content = archive.read_bytes()
    else:
        print(f"Downloading {URL}", flush=True)
        with urlopen(URL, timeout=120) as response:
            content = response.read()
    if hashlib.sha256(content).hexdigest() != SHA256:
        raise ValueError(f"Unexpected SHA-256 for {archive}")
    if not archive.exists():
        archive.write_bytes(content)
    return archive


def main():
    BUILD.mkdir(exist_ok=True)
    archive = get_archive()
    seven_zip = shutil.which("7z") or shutil.which("7zz")
    if seven_zip:
        extract = [seven_zip, "e", "-so", str(archive)]
    else:
        tar = shutil.which("bsdtar") or shutil.which("tar.exe")
        if not tar:
            raise RuntimeError("Install 7-Zip or bsdtar to extract the Pikafish release")
        extract = [tar, "-xOf", str(archive)]

    for member, destinations in FILES.items():
        data = subprocess.check_output([*extract, member])
        if not data:
            raise ValueError(f"Missing or empty release member: {member}")
        for name in destinations:
            target = BUILD / "engines" / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            if target.name == "pikafish":
                target.chmod(0o755)
            print(f"{target}: {len(data)} bytes")


if __name__ == "__main__":
    main()
