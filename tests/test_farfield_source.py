from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from py4cst.ffs import Dumper, Farfield, Parser


def farfield(num_phi=73):
    ff = Farfield()
    ff.init_samples_with_zeros(37, num_phi)
    # Distinct value per phi column, with phi = 360 repeating phi = 0.
    ff.samples[:, :, 0] = np.arange(num_phi) % 72
    ff.set_frequency(5.5e9)
    ff.set_position(np.array([1., 2., 3.]))
    ff.set_z_axis(np.array([0., 1., 0.]))
    ff.set_x_axis(np.array([0., 0., 1.]))
    return ff


class FarfieldSourceTests(unittest.TestCase):
    def test_phi_step_with_and_without_duplicate_column(self):
        ff = farfield()
        self.assertAlmostEqual(ff.get_phi_step_deg(), 5)
        ff.remove_duplicate_phi_samples()
        self.assertEqual(ff.get_num_phi_samples(), 72)
        self.assertAlmostEqual(ff.get_phi_step_deg(), 5)
        self.assertAlmostEqual(ff.get_phi_step_rad(), np.deg2rad(5))
        self.assertAlmostEqual(ff.get_phi_vec_deg()[-1], 355)
        self.assertEqual(ff.get_index_of_phi_deg(350), 70)

    def test_removing_duplicates_twice_keeps_real_samples(self):
        ff = farfield()
        ff.remove_duplicate_phi_samples()
        ff.remove_duplicate_phi_samples()
        self.assertEqual(ff.get_num_phi_samples(), 72)

    def test_trimmed_farfield_dumps_a_full_circle(self):
        original, trimmed = farfield(), farfield()
        trimmed.remove_duplicate_phi_samples()
        texts = []
        for ff in (original, trimmed):
            dumper = Dumper()
            dumper.add_farfield(ff)
            texts.append(dumper.dump_to_string())
        self.assertEqual(texts[0], texts[1])
        parser = Parser()
        parser.parse_string(texts[1])
        parsed = parser.get_farfields()[0]
        self.assertAlmostEqual(parsed.get_phi_step_deg(), 5)
        np.testing.assert_allclose(parsed.get_samples(), original.get_samples())

    def test_add_and_subtract_keep_frequency_and_placement(self):
        a, b = farfield(), farfield()
        for result, factor in ((a + b, 2), (a - b, 0)):
            np.testing.assert_allclose(result.get_samples(), factor*a.get_samples())
            self.assertEqual(result.get_frequency(), 5.5e9)
            np.testing.assert_array_equal(result.get_position(), [1, 2, 3])
            np.testing.assert_array_equal(result.get_z_axis(), [0, 1, 0])
            np.testing.assert_array_equal(result.get_x_axis(), [0, 0, 1])

    def test_sum_does_not_share_placement_arrays(self):
        a, b = farfield(), farfield()
        result = a + b
        result.get_position()[0] = 99
        self.assertEqual(a.get_position()[0], 1)

    def test_add_and_subtract_keep_phi_layout(self):
        a, b = farfield(), farfield()
        a.remove_duplicate_phi_samples()
        b.remove_duplicate_phi_samples()
        self.assertAlmostEqual((a + b).get_phi_step_deg(), 5)
        self.assertAlmostEqual((a - b).get_phi_step_deg(), 5)


if __name__ == "__main__":
    unittest.main()
