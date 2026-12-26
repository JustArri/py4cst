"""Values, names and return values of individual mapped methods."""
import ast
import unittest
from test_geometry_history import ROOT, Provider, generated_class
from tools.generate_vba_wrappers import WrapperGen


class QueryProvider(Provider):
    def __init__(self, text="", values=()):
        super().__init__()
        self.text, self.values = text, values

    def query_method(self, obj, method, *args):
        super().query_method(obj, method, *args)
        return self.text

    def query_method_t(self, obj, method, return_type, *args):
        super().query_method_t(obj, method, return_type, *args)
        return tuple(self.values)

    def query_method_list(self, obj, method, *args):
        self.events.append(("query_list", obj, method, args))
        return list(self.values)


class MappingMethodTests(unittest.TestCase):
    def cached_args(self, wrapper, method, *args):
        p = Provider()
        getattr(generated_class(wrapper)(p), method)(*args, cache=True, flush_cache=None)
        item = p.history.history[-1]
        return item.method_name, item.method_args

    def test_diode_temperatures_are_sent_in_kelvin(self):
        for wrapper in ("lumped_element", "lumped_face_element"):
            for method, value in (("set_temperature_kelvin", 298.15),
                                  ("set_temperature_celsius", 25),
                                  ("set_temperature_fahrenheit", 77)):
                with self.subTest(wrapper=wrapper, method=method):
                    name, args = self.cached_args(wrapper, method, value)
                    self.assertEqual(name, "SetT")
                    self.assertAlmostEqual(args[0], 298.15)

    def test_material_alpha_uses_percent_transparency(self):
        for alpha, transparency in ((1.0, 0), (0.65, 35), (0.0, 100)):
            name, args = self.cached_args("material", "set_color_alpha", alpha)
            self.assertEqual(name, "Transparency")
            self.assertAlmostEqual(args[0], transparency)

    def test_mesh_adaption_methods_are_all_reachable(self):
        for method, args, native in (
                ("set_cell_increase_factor", (0.5,), "CellIncreaseFactor"),
                ("add_1d_result_stop_criterion", ("r", 0.1, 2), "Add1DResultStopCriterion"),
                ("set_linear_growth_limitation", (30,), "SetLinearGrowthLimitation"),
                ("set_enable_linear_growth_limitation", (True,), "EnableLinearGrowthLimitation")):
            with self.subTest(method=method):
                self.assertEqual(self.cached_args("mesh_adaption_3d", method, *args)[0], native)

    def test_generator_rejects_duplicate_python_names(self):
        with self.assertRaisesRegex(ValueError, "duplicate method"):
            WrapperGen('object = "Test"\n[[methods]]\nname = "Go"\n'
                       '[[methods]]\nname = "Run"\npy_name = "go"\n').generate()

    def test_farfield_getters_return_values(self):
        cls = generated_class("farfield_plot")
        self.assertEqual(cls(QueryProvider("1.5")).get_list_item(0, "radius"), 1.5)
        self.assertEqual(cls(QueryProvider("-2.5")).get_phase_center_result("x", "avg"), -2.5)
        p = QueryProvider(values=("1.5", "-2"))
        self.assertEqual(cls(p).get_list("radius"), [1.5, -2.0])
        self.assertEqual(p.events, [("query_list", "FarfieldPlot", "GetList", ("radius",))])

    def test_lumped_element_name_iteration(self):
        cls = generated_class("lumped_element")
        self.assertEqual(cls(QueryProvider(values=(True, "R1"))).get_next_name(), "R1")
        self.assertIsNone(cls(QueryProvider(values=(False, ""))).get_next_name())

    def test_example_substrate_sets_permittivity(self):
        tree = ast.parse((ROOT / "examples/example002-simple-structure-gen.py").read_text())
        call = next(n for n in ast.walk(tree) if isinstance(n, ast.Call)
                    and getattr(n.func, "attr", "") == "prepare_simple_material")
        self.assertEqual({k.arg: k.value.value for k in call.keywords}, {"rel_permitivity": 3.0})


if __name__ == "__main__":
    unittest.main()
