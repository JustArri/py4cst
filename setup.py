"""Generates the VBA wrappers before each build, they are not stored in the repository."""

from pathlib import Path
import sys

from setuptools import setup

ROOT = Path(__file__).resolve().parent
OUT_DIR = ROOT / "src" / "py4cst" / "cst" / "wrappers"

sys.path.insert(0, str(ROOT / "tools"))
from generate_vba_wrappers import clean_old_files, generate_stubs  # noqa: E402

# This has to happen before setup() looks for packages
OUT_DIR.mkdir(parents=True, exist_ok=True)
clean_old_files(OUT_DIR)
generate_stubs(ROOT / "vba_mappings", OUT_DIR)

setup()
