"""The runtime and the release workflow must choose the same native engine."""

from pathlib import Path
import unittest
from unittest.mock import patch

from xiangqi_pyqt import resource_path


class PlatformTests(unittest.TestCase):
    def test_native_build_inputs(self):
        root = Path("checkout")
        for os_name, system in (("win32", "windows"), ("linux", "linux"), ("darwin", "macos")):
            for machine, arch in (("AMD64", "x64"), ("x86_64", "x64"),
                                  ("aarch64", "arm64"), ("ARM64", "arm64")):
                target = f"{system}-{arch}"
                with self.subTest(target=target), patch("sys.platform", os_name), \
                        patch("platform.machine", return_value=machine), \
                        patch.object(resource_path, "_supports_avx2", return_value=False):
                    self.assertEqual(resource_path.get_platform_target(), target)
                    choices = list(resource_path.local_engine_candidates(root))
                    name = "pikafish.exe" if system == "windows" else "pikafish"
                    self.assertEqual(choices[0], root / "build" / "engines" / target / name)
                    self.assertFalse(any("avx2" in item.name for item in choices))
                    if target != "macos-arm64":
                        self.assertFalse(any("apple-silicon" in item.name for item in choices))

    def test_wheel_uses_its_own_engine_and_network_together(self):
        base = Path.cwd() / "site-packages" / "xiangqi_pyqt"
        for system, name in (("win32", "pikafish.exe"), ("linux", "pikafish"), ("darwin", "pikafish")):
            engine = base / "engine" / name
            network = engine.with_name("pikafish.nnue")
            files = {engine, network}
            with self.subTest(system=system), patch("sys.platform", system), \
                    patch.object(resource_path, "get_base_path", return_value=str(base)), \
                    patch.object(Path, "is_file", lambda path: path in files), \
                    patch("os.access", return_value=True), patch("shutil.which", return_value=None) as which:
                self.assertEqual(resource_path.get_engine_path(""), str(engine))
                self.assertEqual(resource_path.get_engine_working_directory(str(engine)), str(engine.parent))
                which.assert_not_called()
                files.remove(network)
                self.assertEqual(resource_path.get_default_engine_path(), "")

    def test_unsupported_cpu_does_not_pick_x64_engine(self):
        with patch("platform.machine", return_value="i386"):
            self.assertEqual(resource_path.get_platform_target(), "")
            self.assertFalse(list(resource_path.local_engine_candidates(Path("checkout"))))
