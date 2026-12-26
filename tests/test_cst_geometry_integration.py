"""Opt-in licensed CST smoke checks: PY4CST_RUN_CST=1 with supported Python.

Generate wrappers before running this suite; it opens its own new CST session.
"""
import os
from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))


@unittest.skipUnless(os.environ.get("PY4CST_RUN_CST") == "1", "requires licensed CST and explicit opt-in")
class CSTGeometryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from py4cst.cst import Interface
        cls.interface = Interface(start_mode=Interface.StartMode.New)

    @classmethod
    def tearDownClass(cls):
        cls.interface.close()

    def setUp(self):
        from py4cst.cst.wrappers import Solid, Transform
        self.project = self.interface.new_microwave_studio_project()
        self.solid = Solid(self.project)
        self.transform = Transform(self.project)

    def tearDown(self):
        self.project.close()

    def brick(self, name, xmin, xmax, material="PEC"):
        from py4cst.cst.wrappers import Brick
        brick = Brick(self.project)
        brick.reset()
        brick.set_name(name)
        brick.set_component("cell")
        brick.set_material(material)
        brick.set_x_range(xmin, xmax)
        brick.set_y_range(0, 1)
        brick.set_z_range(0, 1)
        brick.create()

    def test_cache_overrides_rebuild(self):
        from py4cst.cst.wrappers import Component, Brick
        component = Component(self.project)
        component.create("cell", cache=True, flush_cache=None)
        brick = Brick(self.project)
        brick.reset()
        brick.set_name("cached")
        brick.set_component("cell")
        brick.set_material("PEC")
        brick.set_x_range(0, 1)
        brick.set_y_range(0, 1)
        brick.set_z_range(0, 1)
        brick.create(flush_cache="Component and brick")
        self.assertAlmostEqual(self.volume("cell:cached"), 1)
        self.solid.rename("cell:cached", "renamed", cache=False, flush_cache=None)
        self.assertAlmostEqual(self.volume("cell:renamed"), 1)
        self.project.get_modeler().full_history_rebuild()
        self.assertAlmostEqual(self.volume("cell:renamed"), 1)

    def test_new_project_object_keeps_earlier_history_on_rebuild(self):
        # CST drops the previous history entry when the next one has the same title.
        from py4cst.cst import Project
        original = self.project
        self.brick("a", 0, 1)
        self.project = Project(original.native_obj, self.interface)
        try:
            self.brick("b", 2, 3)
        finally:
            self.project = original
        self.assertEqual(self.names(), {"cell:a", "cell:b"})
        self.project.get_modeler().full_history_rebuild()
        self.assertEqual(self.names(), {"cell:a", "cell:b"})

    def test_quotes_and_commas_in_text_round_trip(self):
        from py4cst.cst import VBATypeName
        text = 'say "hi", twice'
        params = self.project.get_parameters()
        params.store("direct", 1, text)
        self.assertEqual(params.get_description("direct"), text)
        history = self.project.get_history_list_generator()
        history.invoke_method(None, "StoreParameterWithDescription", "recorded", "2", text)
        self.assertEqual(params.get_description("recorded"), text)
        self.assertEqual(self.project.query_function_t(
            "GetParameterDescription", VBATypeName.String, "direct"), (text,))

    def test_multi_value_query_with_text(self):
        from py4cst.cst.wrappers import LumpedElement
        element = LumpedElement(self.project)
        element.reset()
        element.set_name("R1")
        element.set_type(LumpedElement.Type.RLC_SERIAL)
        element.set_resistance(50)
        element.set_point1((0, 0, 0))
        element.set_point2((1, 0, 0))
        element.create()
        element.start_name_iteration()
        self.assertEqual(element.get_next_name(), "R1")
        self.assertIsNone(element.get_next_name())
        properties = element.get_properties("R1")
        self.assertEqual(len(properties), 8)
        self.assertIn(LumpedElement.Type.RLC_SERIAL.value, str(properties).lower())
        self.assertEqual(properties[1], 50)

    def test_material_and_brick_defaults_rebuild(self):
        from py4cst.cst.wrappers import Material
        from py4cst import material_utils
        mat = Material(self.project)
        material_utils.prepare_simple_material_tand(
            mat, rel_permitivity=9.8, el_tan_delta=0.0005,
            el_tan_delta_freq=10e9)
        mat.set_name("HistoryDielectric")
        material_utils.set_appearance(mat, (0.8, 0.5, 0.2, 1.0))
        mat.create()
        self.brick("ceramic", 0, 1, "HistoryDielectric")
        self.assertAlmostEqual(self.volume("cell:ceramic"), 1)
        self.project.get_modeler().full_history_rebuild()
        self.assertAlmostEqual(self.volume("cell:ceramic"), 1)
        self.assertEqual(self.solid.query_method_str(
            "GetMaterialNameForShape", "cell:ceramic"), "HistoryDielectric")

    def volume(self, name):
        return self.solid.query_method_float("GetVolume", name)

    def names(self):
        count = self.solid.query_method_int("GetNumberOfShapes")
        return {name for i in range(count + 1)
                if (name := self.solid.query_method_str("GetNameOfShapeFromIndex", i))}

    def inside(self, name, point):
        return self.solid.query_method_bool("IsPointInsideShape", *point, name)

    def test_booleans_and_rebuild(self):
        # Each subtest uses uniquely named history-created operands.
        for op, expected in (("add", 1.5), ("subtract", 0.5), ("intersect", 0.5), ("insert", None)):
            with self.subTest(operation=op):
                a, b = "a_" + op, "b_" + op
                self.brick(a, 0, 1)
                self.brick(b, 0.5, 1.5)
                getattr(self.solid, f"perform_{op}_operation")("cell:" + a, "cell:" + b)
                live = self.volume("cell:" + a)
                if expected is not None:
                    self.assertAlmostEqual(live, expected, places=7)
                else:
                    self.assertGreater(live, 0)
                self.project.get_modeler().full_history_rebuild()
                self.assertAlmostEqual(self.volume("cell:" + a), live, places=7)

    def test_copy_then_rebuild(self):
        self.brick("seed", 0, 1)
        t = self.transform
        t.reset()
        t.set_name("cell:seed")
        t.set_multiple_objects(True)
        t.set_number_of_repetitions(1)
        t.set_vector((2, 0, 0))
        t.transform("Shape", "Translate")
        self.assertAlmostEqual(self.volume("cell:seed"), 1, places=7)
        self.assertEqual(self.solid.query_method_int("GetNumberOfShapes"), 2)
        copies = self.names() - {"cell:seed"}
        self.assertEqual(len(copies), 1)
        copy = copies.pop()
        self.assertTrue(self.inside(copy, (2.5, 0.5, 0.5)))
        self.assertFalse(self.inside(copy, (0.5, 0.5, 0.5)))
        self.project.get_modeler().full_history_rebuild()
        self.assertAlmostEqual(self.volume("cell:seed"), 1, places=7)
        self.assertEqual(self.solid.query_method_int("GetNumberOfShapes"), 2)

    def test_rotate_and_manual_batch(self):
        self.brick("rect", 0, 2)
        t = self.transform
        t.reset()
        t.set_name("cell:rect")
        t.set_origin("Free")
        t.set_center((0, 0, 0))
        t.set_angle((0, 0, 90))
        t.transform("Shape", "Rotate")
        self.assertTrue(self.inside("cell:rect", (-0.5, 1, 0.5)))
        self.assertAlmostEqual(self.volume("cell:rect"), 2)
        self.project.get_modeler().full_history_rebuild()
        self.assertTrue(self.inside("cell:rect", (-0.5, 1, 0.5)))
        self.brick("a", 0, 1)
        self.brick("b", 0.5, 1.5)
        t.reset()
        t.set_name("cell:a")
        t.set_vector((0.25, 0, 0))
        t.transform("Shape", "Translate", flush_cache=None)
        self.solid.perform_add_operation("cell:a", "cell:b", flush_cache=None)
        self.project.generate_history_list_from_cache("Manual batch")
        self.assertAlmostEqual(self.volume("cell:a"), 1.25)
        self.project.get_modeler().full_history_rebuild()
        self.assertAlmostEqual(self.volume("cell:a"), 1.25)

    def test_direct_execution(self):
        self.brick("seed", 0, 1)
        t = self.transform
        t.set_save_history(False)
        self.solid.set_save_history(False)
        t.reset()
        t.set_name("cell:seed")
        t.set_multiple_objects(True)
        t.set_number_of_repetitions(1)
        t.set_vector((0.5, 0, 0))
        before = self.names()
        t.transform("Shape", "Translate")
        copy, = self.names() - before
        self.solid.perform_add_operation("cell:seed", copy)
        self.assertAlmostEqual(self.volume("cell:seed"), 1.5)
        self.assertFalse(self.project.get_history_list_generator().history)

    def test_two_level_menger_rebuild(self):
        self.brick("seed", 0, 1)
        positions = [(x,y,z) for x in range(3) for y in range(3) for z in range(3)
                     if (x == 1) + (y == 1) + (z == 1) <= 1]
        t = self.transform
        for scale in (1, 3):
            copies = []
            for position in positions[1:]:
                before = self.names()
                t.reset()
                t.set_name("cell:seed")
                t.set_multiple_objects(True)
                t.set_number_of_repetitions(1)
                t.set_vector(tuple(scale * v for v in position))
                t.transform("Shape", "Translate")
                copy, = self.names() - before
                copies.append(copy)
            for copy in copies:
                self.solid.perform_add_operation("cell:seed", copy)
            expected = 20 if scale == 1 else 400
            self.assertAlmostEqual(self.volume("cell:seed"), expected, places=6)
            self.project.get_modeler().full_history_rebuild()
            self.assertAlmostEqual(self.volume("cell:seed"), expected, places=6)
            self.assertEqual(self.names(), {"cell:seed"})
        self.assertTrue(self.inside("cell:seed", (0.5, 0.5, 0.5)))
        self.assertFalse(self.inside("cell:seed", (4.5, 4.5, 4.5)))


if __name__ == "__main__":
    unittest.main()
