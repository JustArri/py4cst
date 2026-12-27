"""History defaults and dispatch for the complete mapping collection."""
import ast
import os
from pathlib import Path
import unittest
from test_geometry_history import ROOT, Provider, generated_class
from tools.generate_vba_wrappers import WrapperGen, check_toml, get_param_save_history


class WrapperHistoryDefaultsTests(unittest.TestCase):
    def test_default_true_explicit_opt_out_and_validation(self):
        self.assertIs(get_param_save_history({}), True)
        self.assertIs(get_param_save_history({"save_history": True}), True)
        self.assertIs(get_param_save_history({"save_history": False}), False)
        for invalid in (None, 0, "false"):
            with self.assertRaises(TypeError):
                get_param_save_history({"save_history": invalid})

    def test_all_mappings_compile_and_use_declared_defaults(self):
        for path in sorted((ROOT / "vba_mappings").glob("*.toml")):
            with self.subTest(wrapper=path.stem):
                data = check_toml(path.read_text())
                cls = generated_class(path.stem)
                provider = Provider()
                wrapper = cls(provider)
                self.assertEqual(wrapper.save_history, data.get("save_history", True))
                self.assertEqual(provider.events, [])
                code = WrapperGen(path.read_text()).generate()
                compile(code, str(path), "exec")
                # Queries always retain a query dispatch; explicit exceptions must
                # never be turned into record/cache calls by the default change.
                tree = ast.parse(code)
                generated_methods = {n.name: n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
                from tools.generate_vba_wrappers import vba_name_to_python
                for method in data.get("methods", []):
                    py = method.get("py_name", vba_name_to_python(method["name"]))
                    calls = [n.func.attr for n in ast.walk(generated_methods[py])
                             if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)]
                    if method.get("record_result"):
                        self.assertIn("record_method_int", calls)
                        self.assertIn("cache_method", calls)
                    elif method.get("return_type") is not None:
                        self.assertTrue(any(c.startswith("query_method_") for c in calls))
                        self.assertNotIn("record_method", calls)
                        self.assertNotIn("cache_method", calls)
                    elif method.get("record_history") is False:
                        self.assertIn("invoke_method", calls)
                        self.assertNotIn("record_method", calls)
                        self.assertNotIn("cache_method", calls)
                    else:
                        self.assertIn("cache_method" if method.get("cache") else "record_method", calls)
                    if method.get("flush_cache"):
                        self.assertIn("flush_cache", calls)

    def test_mappings_with_cached_methods_can_flush_them(self):
        for path in sorted((ROOT / "vba_mappings").glob("*.toml")):
            methods = check_toml(path.read_text()).get("methods", [])
            if any(method.get("cache") for method in methods):
                with self.subTest(wrapper=path.stem):
                    self.assertTrue(any(method.get("flush_cache") for method in methods))

    def test_loft_create_records_all_settings(self):
        provider = Provider()
        loft = generated_class("loft")(provider)
        loft.reset()
        loft.set_name("l")
        loft.set_component("c")
        loft.set_material("PEC")
        loft.set_tangency(0.25)
        self.assertEqual(provider.events, [])
        loft.create()
        self.assertEqual(provider.events, [("history", "Create Loft:0", os.linesep.join([
            "Loft.Reset()", 'Loft.Name("l")', 'Loft.Component("c")', 'Loft.Material("PEC")',
            "Loft.Tangency(0.25)", "Loft.CreateNew()", ""]))])

    def test_brick_create_records_setters_and_create_once(self):
        provider = Provider()
        brick = generated_class("brick")(provider)
        brick.reset()
        brick.set_name("Cell")
        brick.set_component("Menger")
        brick.set_material("Ceramic")
        brick.set_x_range(0, 1)
        brick.set_y_range(0, 1)
        brick.set_z_range(0, 1)
        self.assertEqual(provider.events, [])
        brick.create()
        self.assertEqual(len(provider.events), 1)
        self.assertEqual(provider.events[0], ("history", "Create Brick:0", os.linesep.join([
            "Brick.Reset()", 'Brick.Name("Cell")', 'Brick.Component("Menger")',
            'Brick.Material("Ceramic")', "Brick.Xrange(0, 1)", "Brick.Yrange(0, 1)",
            "Brick.Zrange(0, 1)", "Brick.Create()", ""])))

    def test_material_extended_setters_keep_order_until_create(self):
        p = Provider()
        mat = generated_class("material")(p)
        mat.reset()
        mat.set_name("Test")
        mat.reset_tabulated_compact_model_list()
        mat.add_tabulated_surface_impedance_value(1, 2+3j)
        self.assertEqual(p.events, [])
        mat.create()
        self.assertEqual(len(p.events), 1)
        code = p.events[0][2]
        expected = ["Material.Reset()", 'Material.Name("Test")',
                    "Material.ResetTabulatedCompactModelList()",
                    "Material.AddTabulatedSurfaceImpedanceValue(1, 2.0, 3.0)",
                    "Material.Create()"]
        positions = [code.index(command) for command in expected]
        self.assertEqual(positions, sorted(positions))

    def test_monitor_reset_is_deferred_with_configuration(self):
        p = Provider()
        monitor = generated_class("monitor")(p)
        monitor.reset()
        monitor.set_name("Test")
        self.assertEqual(p.events, [])
        monitor.create()
        self.assertEqual(len(p.events), 1)
        self.assertTrue(p.events[0][2].startswith("Monitor.Reset()" + os.linesep))

    def test_runtime_calls_and_explicit_wrapper_opt_outs_stay_direct(self):
        for name, method, args in [("hf_solver", "start_ar_filter", ()), ("mesh", "update", ()),
                ("optimizer", "start", ()), ("parameter_sweep", "start", ()),
                ("component", "hide_all", ()), ("stl", "write", ())]:
            with self.subTest(wrapper=name):
                p = Provider()
                wrapper = generated_class(name)(p)
                getattr(wrapper, method)(*args)
                self.assertEqual(len(p.events), 1)
                self.assertEqual(p.events[0][0], "direct")
        for name in ("farfield_plot", "post_process_1d"):
            p = Provider()
            wrapper = generated_class(name)(p)
            wrapper.reset()
            self.assertFalse(wrapper.save_history)
            self.assertEqual(p.events[0][0], "direct")

    def test_new_default_still_allows_manual_batch_and_direct_mode(self):
        p = Provider()
        brick = generated_class("brick")(p)
        brick.reset()
        brick.set_name("a")
        brick.cache_method("Create")
        brick.reset()
        brick.set_name("b")
        brick.cache_method("Create")
        self.assertEqual(p.events, [])
        p.history.flush_cache("Two bricks")
        self.assertEqual(len(p.events), 1)
        self.assertEqual(p.events[0][2].count("Brick.Create()"), 2)
        brick.set_save_history(False)
        brick.reset()
        brick.create()
        self.assertEqual([e[0] for e in p.events], ["history", "direct", "direct"])


if __name__ == "__main__":
    unittest.main()
