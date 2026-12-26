"""Result helpers; these modules import the generated wrappers."""
import unittest
from test_geometry_history import ROOT, Provider

WRAPPERS = ROOT / "src/py4cst/cst/wrappers/__init__.py"


class Item:
    def __init__(self, run_id):
        self.run_id = run_id

    def get_length(self):
        return self.run_id + 1

    def get_x_data(self):
        return [self.run_id]*self.get_length()

    get_y_data = get_x_data


class Results:
    def get_3d(self):
        return self

    def get_result_item(self, path, run_id=0, load_impedances=True):
        return Item(run_id)


@unittest.skipUnless(WRAPPERS.exists(), "requires generated wrappers")
class ResultTests(unittest.TestCase):
    def test_s_matrices_use_run_id_with_and_without_custom_names(self):
        from py4cst.results import SMatrices
        for naming in (None, lambda a, b: f"S{a},{b}"):
            with self.subTest(custom=naming is not None):
                s = SMatrices(Results(), 2, naming)
                self.assertEqual(s.get_num_samples(3), 4)
                self.assertEqual(s.get_frequencies(3), [3]*4)
                self.assertEqual(s.get_matrices(3).shape, (2, 2, 4))
                self.assertTrue((s.get_matrices(3) == 3).all())

    def test_unselected_s_parameter_has_a_clear_error(self):
        from py4cst.results import SParameter
        for method in ("get_num_samples", "get_frequencies", "get_values"):
            with self.assertRaisesRegex(RuntimeError, "No S-Parameters selected"):
                getattr(SParameter(Results()), method)()

    def test_exporter_marks_removed_phi_column(self):
        from py4cst.ffs import Farfield
        from py4cst.results import ASCIIFarfieldExporter
        exporter = ASCIIFarfieldExporter()
        exporter.current_ffs = Farfield()
        exporter.current_ffs.init_samples_with_zeros(37, 73)
        exporter._ASCIIFarfieldExporter__remove_duplicate_samples()
        self.assertEqual(exporter.get_complex_theta_phi().shape, (37, 72, 2))
        self.assertAlmostEqual(exporter.current_ffs.get_phi_step_deg(), 5)

    def test_hexahedral_mesh_helper(self):
        from py4cst.mesh_utils import set_hexahedral_type
        p = Provider()
        set_hexahedral_type(p)
        code = "".join(event[2] for event in p.events)
        self.assertIn('Mesh.MeshType("PBA")', code)
        self.assertIn('MeshSettings.SetMeshType("Hex")', code)


if __name__ == "__main__":
    unittest.main()
