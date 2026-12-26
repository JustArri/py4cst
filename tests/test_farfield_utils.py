import contextlib
import io
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from py4cst import farfield_utils

# 5 degree grid as exported: both poles included, duplicate phi = 360 dropped.
GRID = (37, 72)
FULL_SPHERE = 4*np.pi


class FarfieldUtilsTests(unittest.TestCase):
    def test_theta_step_deg_matches_grid_spacing(self):
        ff = np.ones(GRID)
        step = farfield_utils.get_theta_step_deg(ff)
        self.assertAlmostEqual(step, 5)
        np.testing.assert_allclose(np.diff(farfield_utils.get_theta_vec_deg(ff)), step)

    def test_theta_step_rad_matches_grid_spacing(self):
        ff = np.ones(GRID)
        step = farfield_utils.get_theta_step_rad(ff)
        self.assertAlmostEqual(step, np.deg2rad(5))
        np.testing.assert_allclose(np.diff(farfield_utils.get_theta_vec_rad(ff)), step)

    def test_single_component_inner_product_covers_sphere(self):
        ones = np.ones(GRID)
        result = farfield_utils.get_inner_product_single_comp(ones, ones)
        self.assertAlmostEqual(result/FULL_SPHERE, 1, delta=0.002)

    def test_inner_product_covers_sphere(self):
        ff = np.zeros((*GRID, 2))
        ff[:, :, 0] = 1
        with contextlib.redirect_stdout(io.StringIO()):
            total, theta, phi = farfield_utils.get_inner_product(ff, ff)
        self.assertAlmostEqual(total/FULL_SPHERE, 1, delta=0.002)
        self.assertAlmostEqual(theta, total)
        self.assertEqual(phi, 0)
        single = farfield_utils.get_inner_product_single_comp(ff[:, :, 0], ff[:, :, 0])
        self.assertAlmostEqual(total, single)

    def test_inner_product_prints_nothing(self):
        ff = np.zeros((*GRID, 2))
        ff[:, :, 0] = 1
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            farfield_utils.get_inner_product(ff, ff)
        self.assertEqual(output.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
