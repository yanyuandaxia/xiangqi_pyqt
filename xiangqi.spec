# -*- mode: python ; coding: utf-8 -*-
"""Build one native executable, using only project-local engine resources."""
import os
from pathlib import Path
import sys

root = Path(SPECPATH).resolve()
sys.path.insert(0, str(root))
from xiangqi_pyqt.resource_path import get_platform_target, local_engine_candidates

target = get_platform_target()
requested = os.environ.get("XIANGQI_TARGET")
if not target or (requested is not None and requested != target):
    raise SystemExit(f"Cannot build {requested!r} with this Python ({target or 'unsupported platform'})")

assets = root / "build" / "engines"
candidates = local_engine_candidates(root)
engine = next(candidates)
weights = assets / "pikafish.nnue"
if requested is None and not engine.is_file():
    # Local builds may use the original, CPU-compatible engine/NNUE pair.
    engine = next((file for file in candidates if file.is_file()), engine)
    weights = root / "pikafish.nnue"

for file in (engine, weights):
    if not file.is_file() or not file.stat().st_size:
        raise SystemExit(f"Missing build input for {target}: {file}")

datas = [(str(root / "xiangqi_pyqt" / "xiangqi_pyqt.png"), "."), (str(weights), ".")]
for license_name in ("Copying.txt", "NNUE-License.md"):
    if (assets / license_name).is_file():
        datas.append((str(assets / license_name), "."))

a = Analysis(
    [str(root / "main.py")],
    pathex=[str(root)],
    binaries=[(str(engine), ".")],
    datas=datas,
)
pyz = PYZ(a.pure)
icon = root / "xiangqi_pyqt.ico"
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name=f"xiangqi-pyqt-{target}",
    console=False,
    upx=False,
    icon=str(icon) if sys.platform == "win32" and icon.is_file() else None,
)
