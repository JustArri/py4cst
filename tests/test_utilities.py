"""Parameter sweep, material library and farfield plot helpers."""
from pathlib import Path
import sys
import tempfile
import unittest
import warnings

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from py4cst import ffplot
from py4cst.material_library import Material
from py4cst.parameter_sweep import ParameterSweep


class Store:
    def __init__(self):
        self.stored = []

    def store(self, name, value):
        self.stored.append((name, value))


class Modeler:
    def add_to_history(self, title, code):
        self.title, self.code = title, code

    def get_modeler(self):
        return self


class ParameterSweepTests(unittest.TestCase):
    def test_empty_value_list_is_rejected_before_anything_is_stored(self):
        for empty in ([], np.array([])):
            store = Store()
            sweep = ParameterSweep(store)
            sweep.set_parameter("x", [1, 2])
            sweep.set_parameter("y", empty)
            sweep.set_callback_start_simulation(lambda: None)
            with self.assertRaisesRegex(RuntimeError, "'y'"):
                sweep.start()
            self.assertEqual(store.stored, [])

    def test_all_combinations_are_visited(self):
        seen = []
        sweep = ParameterSweep(Store())
        sweep.set_parameter("x", [0, 1])
        sweep.set_parameter("y", np.array([2, 3]))
        sweep.set_callback_start_simulation(lambda: None)
        sweep.set_callback_after_iteration(lambda v: seen.append((v["x"], v["y"])))
        sweep.start()
        self.assertEqual(seen, [(0, 2), (1, 2), (0, 3), (1, 3)])


class MaterialLibraryTests(unittest.TestCase):
    def test_second_file_replaces_the_first(self):
        with tempfile.TemporaryDirectory() as folder:
            first, second = Path(folder, "First.mtd"), Path(folder, "Second.mtd")
            first.write_text('[Definition]\n.Epsilon "2"\n')
            # Lines before any section header must not count as a definition.
            second.write_text('stray\n[Definition]\n.Epsilon "3"\n')
            material = Material()
            material.load_from_file(str(first))
            with warnings.catch_warnings():
                warnings.simplefilter("error", ResourceWarning)
                material.load_from_file(str(second))
        modeler = Modeler()
        material.import_to_project(modeler)
        self.assertEqual(modeler.title, "Define material: Second")
        self.assertIn('.Epsilon "3"', modeler.code)
        self.assertNotIn('.Epsilon "2"', modeler.code)
        self.assertNotIn("stray", modeler.code)


class FarfieldPlotTests(unittest.TestCase):
    def test_constant_field_plots_without_dividing_by_zero(self):
        self.addCleanup(plt.close, "all")
        with np.errstate(all="raise"):
            ffplot.new_figure()
            ffplot.plot_farfield_lin(
                np.ones((37, 72)), np.linspace(0, 180, 37), np.arange(72)*5.)


if __name__ == "__main__":
    unittest.main()
