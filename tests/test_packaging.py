import importlib.util
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
BUILD_TOOLS = all(importlib.util.find_spec(name) for name in ("setuptools", "wheel"))


@unittest.skipUnless(BUILD_TOOLS, "requires setuptools and wheel")
class PackagingTests(unittest.TestCase):
    """Builds from a copy without wrappers, like a fresh clone of the repository."""

    def setUp(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.temp = Path(temp_dir.name)
        self.clone = self.temp / "clone"
        self.clone.mkdir()
        ignore = shutil.ignore_patterns("wrappers", "__pycache__", "*.egg-info")
        for name in ("src", "tools", "vba_mappings"):
            shutil.copytree(ROOT / name, self.clone / name, ignore=ignore)
        for name in ("pyproject.toml", "setup.py", "MANIFEST.in", "README.md", "LICENSE"):
            if (ROOT / name).exists():
                shutil.copy(ROOT / name, self.clone)

    def build(self, project, kind):
        out_dir = self.temp / kind
        out_dir.mkdir()
        code = f"import sys; from setuptools import build_meta; build_meta.build_{kind}(sys.argv[1])"
        result = subprocess.run(
            [sys.executable, "-c", code, str(out_dir)], cwd=project,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.assertEqual(result.returncode, 0, result.stdout)
        return next(out_dir.iterdir())

    def assert_has_wrappers(self, wheel_path):
        with zipfile.ZipFile(wheel_path) as wheel:
            names = {n for n in wheel.namelist() if n.startswith("py4cst/cst/wrappers/")}
        modules = {p.stem for p in (ROOT / "vba_mappings").iterdir()} | {"__init__"}
        self.assertEqual(names, {f"py4cst/cst/wrappers/{m}.py" for m in modules})

    def test_wheel_from_clone_has_wrappers(self):
        self.assert_has_wrappers(self.build(self.clone, "wheel"))

    def test_wheel_from_sdist_has_wrappers(self):
        with tarfile.open(self.build(self.clone, "sdist")) as sdist:
            sdist.extractall(self.temp / "unpacked")
        self.assert_has_wrappers(self.build(next((self.temp / "unpacked").iterdir()), "wheel"))


if __name__ == "__main__":
    unittest.main()
