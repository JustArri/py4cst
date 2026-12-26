import ast
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from tools.generate_vba_wrappers import WrapperGen, check_toml
from py4cst.cst import HistoryListGenerator
import types

def generated_class(name):
    module = types.ModuleType(f"py4cst.cst.wrappers.{name}")
    module.__package__ = "py4cst.cst.wrappers"
    gen = WrapperGen((ROOT / f"vba_mappings/{name}.toml").read_text())
    code = gen.generate()
    exec(compile(code, f"<generated {name}>", "exec"), module.__dict__)
    return getattr(module, gen.class_name)

Solid, Transform = generated_class("solid"), generated_class("transform")


class Provider:
    def __init__(self):
        self.events = []
        self.history = HistoryListGenerator(self)

    def get_history_list_generator(self):
        return self.history

    def add_to_history(self, title, code):
        # Drop the random per-generator ID so tests can compare whole titles.
        suffix = self.history.title_suffix
        assert title.endswith(suffix), title
        self.events.append(("history", title[:-len(suffix)], code))

    def invoke_method(self, obj, method, *args):
        self.events.append(("direct", obj, method, args))

    def query_method(self, obj, method, *args):
        self.events.append(("query", obj, method, args))
        return "7"

    def query_method_t(self, obj, method, return_type, *args):
        self.events.append(("query_t", obj, method, args))
        return (7,)


class GeometryHistoryTests(unittest.TestCase):
    def setUp(self):
        self.p = Provider()
        self.s = Solid(self.p)
        self.t = Transform(self.p)

    def test_boolean_titles_arguments_and_default(self):
        for native, py in (("Add", "add"), ("Subtract", "subtract"),
                           ("Intersect", "intersect"), ("Insert", "insert")):
            with self.subTest(native=native):
                self.assertIsNone(getattr(self.s, f"perform_{py}_operation")("c:a", "c:b"))
                self.assertEqual(self.p.events[-1],
                    ("history", f"Solid: {native}:0",
                     f'Solid.{native}("c:a", "c:b")' + os.linesep))
        self.assertFalse(self.p.history.history)

    def test_transform_setters_copy_and_rotate(self):
        self.t.reset()
        self.t.set_name("c:a")
        self.t.set_multiple_objects(True)
        self.t.set_group_objects(False)
        self.t.set_number_of_repetitions(1)
        self.t.set_vector((1, 2, 3))
        self.assertEqual(self.p.events, [])
        self.t.transform(Transform.What.SHAPE, Transform.How.TRANSLATE)
        self.assertEqual(self.p.events[0], ("history", "Transform:0", os.linesep.join([
            'Transform.Reset()', 'Transform.Name("c:a")',
            'Transform.MultipleObjects(True)', 'Transform.GroupObjects(False)',
            'Transform.Repetitions(1)', 'Transform.Vector(1, 2, 3)',
            'Transform.Transform("Shape", "Translate")', ''])))
        self.t.reset()
        self.t.set_name("c:a")
        self.t.set_angle((0, 0, 90))
        self.t.transform("Shape", "Rotate")
        self.assertIn('Transform.Angle(0, 0, 90)' + os.linesep +
                      'Transform.Transform("Shape", "Rotate")', self.p.events[-1][2])

    def test_interleaved_wrappers_share_ordered_cache(self):
        self.t.reset()
        self.t.set_vector((1, 0, 0))
        self.t.transform("Shape", "Translate")
        self.s.perform_add_operation("c:a", "c:b")
        self.t.set_angle((0, 0, 90))
        self.t.transform("Shape", "Rotate")
        self.s.perform_subtract_operation("c:a", "c:tool")
        self.assertEqual([e[1] for e in self.p.events],
                         ["Transform:0", "Solid: Add:0", "Transform:1", "Solid: Subtract:0"])
        # A Solid execution also drains preceding configuration from another wrapper.
        self.t.reset()
        self.s.delete("c:tool")
        self.assertEqual(self.p.events[-1][2],
                         'Transform.Reset()' + os.linesep + 'Solid.Delete("c:tool")' + os.linesep)

    def test_manual_batch_and_direct_query_boundary(self):
        self.t.cache_method("Reset")
        self.t.cache_method("Name", "c:a")
        self.t.cache_method("Transform", "Shape", "Translate")
        self.s.cache_method("Add", "c:a", "c:b")
        queued = list(self.p.history.history)
        self.s.invoke_method("FastModelUpdate", True)
        self.assertEqual(self.s.query_method_int("ExampleQuery"), 7)
        self.assertEqual(self.s.query_method_t("ExampleQuery", None), (7,))
        self.assertEqual(self.p.history.history, queued)
        self.assertTrue(all(e[0] != "history" for e in self.p.events))
        self.p.history.flush_cache("Batch name")
        self.assertEqual(self.p.events[-1][1], "Batch name:0")
        self.assertEqual(self.p.events[-1][2], os.linesep.join([
            'Transform.Reset()', 'Transform.Name("c:a")',
            'Transform.Transform("Shape", "Translate")', 'Solid.Add("c:a", "c:b")', '']))

    def test_no_history_executes_all_commands_directly(self):
        self.t.set_save_history(False)
        self.s.set_save_history(False)
        self.t.reset()
        self.t.set_vector((2, 0, 0))
        self.t.transform("Shape", "Translate")
        self.s.perform_add_operation("c:a", "c:b")
        self.assertEqual([e[2] for e in self.p.events], ["Reset", "Vector", "Transform", "Add"])
        self.assertTrue(all(e[0] == "direct" for e in self.p.events))
        self.assertFalse(self.p.history.history)

    def test_all_changes_of_solids_are_recorded(self):
        for method, args in [("delete", ("c:a",)), ("rename", ("c:a", "b")),
            ("change_component", ("c:a", "d")), ("change_material", ("c:a", "PEC")),
            ("merge_materials_of_component", ("c",)), ("split_shape", ("a", "c")),
            ("blend_edge", (1,)), ("chamfer_edge1_deg", (1, 45, 1)),
            ("chamfer_edge2_deg", (1, 45, 1)), ("slice_shape", ("c:a", "d")),
            ("thicken_sheet_advanced", ("c:a", "Inside", 1)),
            ("shell_advanced", ("c:a", "Inside", 1)),
            ("fillup_space_advanced", ("c:a", "d", "PEC")),
            ("move_selected_face", ((1, 0, 0),)), ("move_selected_planar_face", (1,)),
            ("offset_selected_faces", (1,)), ("remove_selected_faces", ()),
            ("set_selected_face_radius", (1,)), ("attach_active_wcs", ("c:a",)),
            ("set_use_individual_color", ("c:a",)), ("change_individual_color", ("c:a", (1, 2, 3))),
            ("set_mesh_step_width", ("c:a", (1, 1, 1))), ("set_mesh_extend_width", ("c:a", (1, 1, 1))),
            ("set_automesh_fixpoints", ("c:a",)), ("set_material_based_refinement", ("c:a",)),
            ("set_mesh_properties", ("c:a", "PBA")), ("set_use_for_simulation", ("c:a", False)),
            ("set_use_thin_sheet_mesh_for_shape", ("c:a",)),
            ("set_mesh_refinement", ("c:a", True, 2, False, 1))]:
            with self.subTest(method=method):
                count = len(self.p.events)
                getattr(self.s, method)(*args)
                self.assertEqual([e[0] for e in self.p.events[count:]], ["history"])

    def test_display_settings_are_not_recorded(self):
        for method, args in [("set_fast_model_update", ()), ("set_shape_visualization_accuracy2", (50,)),
                             ("set_shape_visualization_offset", (10,))]:
            with self.subTest(method=method):
                getattr(self.s, method)(*args)
                self.assertEqual(self.p.events[-1][0], "direct")

    def test_mapping_generator_matches_tracked_wrappers(self):
        for name in ("solid", "transform"):
            mapping = (ROOT / f"vba_mappings/{name}.toml").read_text()
            generated = ast.parse(WrapperGen(mapping).generate())
            wrapper_path = ROOT / f"src/py4cst/cst/wrappers/{name}.py"
            tracked = ast.parse(wrapper_path.read_text()) if wrapper_path.exists() else generated
            # Import ordering is immaterial and comes from sets in the generator.
            def classes(tree):
                return ast.dump(next(n for n in tree.body if isinstance(n, ast.ClassDef)))
            self.assertEqual(classes(generated), classes(tracked))
            data = check_toml(mapping)
            for m in data["methods"]:
                if name == "transform":
                    self.assertTrue(m["cache"])
                    if m["name"] == "Transform" or m["name"].endswith(("Curve", "Wire", "Coil")):
                        self.assertTrue(m["flush_cache"])

    def test_generator_rejects_direct_caching_and_returning_cache(self):
        for options in ('record_history = false\ncache = true',
                        'cache = true\nreturn_type = "str"'):
            with self.assertRaises(ValueError):
                WrapperGen('object = "Test"\n[[methods]]\nname = "Go"\n' + options).generate()

    def test_menger_command_smoke(self):
        # Command-only smoke: geometry and replay equivalence require CST.
        positions = [(x, y, z) for x in range(3) for y in range(3) for z in range(3)
                     if (x == 1) + (y == 1) + (z == 1) <= 1]
        self.assertEqual(len(positions), 20)
        for i, pos in enumerate(positions[1:], 1):
            self.t.reset()
            self.t.set_name("cell:seed")
            self.t.set_multiple_objects(True)
            self.t.set_number_of_repetitions(1)
            self.t.set_vector(pos)
            self.t.transform("Shape", "Translate")
            self.s.perform_add_operation("cell:seed", f"cell:seed_{i}")
        self.assertEqual(len(self.p.events), 38)
        self.assertTrue(all(self.p.events[i][1].startswith("Transform:") and
                            self.p.events[i+1][1].startswith("Solid: Add:")
                            for i in range(0, 38, 2)))


if __name__ == "__main__":
    unittest.main()
