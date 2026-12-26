import inspect
import unittest
from test_geometry_history import ROOT, Provider, generated_class
from tools.generate_vba_wrappers import check_toml, vba_name_to_python, WrapperGen


class FlushOverrideTests(unittest.TestCase):
    def test_every_mapping_signature_uses_mapping_default(self):
        for path in (ROOT / "vba_mappings").glob("*.toml"):
            cls = generated_class(path.stem)
            for m in check_toml(path.read_text()).get("methods", []):
                py = m.get("py_name", vba_name_to_python(m["name"]))
                with self.subTest(wrapper=path.stem, method=py):
                    params = inspect.signature(getattr(cls, py)).parameters
                    self.assertEqual(params["flush_cache"].kind, inspect.Parameter.KEYWORD_ONLY)
                    self.assertEqual(params["flush_cache"].default, m.get("flush_cache"))

    def test_public_execution_methods_can_join_one_batch(self):
        p = Provider()
        brick = generated_class("brick")(p)
        t = generated_class("transform")(p)
        solid = generated_class("solid")(p)
        brick.reset()
        brick.set_name("seed")
        brick.create(flush_cache=None)
        t.reset()
        t.set_name("cell:seed")
        t.set_vector((2, 0, 0))
        t.transform("Shape", "Translate", flush_cache=None)
        solid.perform_add_operation("cell:seed", "cell:copy", flush_cache=None)
        self.assertEqual(p.events, [])
        p.history.flush_cache("Batch")
        self.assertEqual(len(p.events), 1)
        code = p.events[0][2]
        self.assertLess(code.index("Brick.Create()"), code.index('Transform.Transform("Shape", "Translate")'))
        self.assertLess(code.index('Transform.Transform("Shape", "Translate")'), code.index("Solid.Add"))
        self.assertNotIn("flush", code)

    def test_rejected_commands_are_not_sent_again(self):
        p = Provider()
        accept, brick = p.add_to_history, generated_class("brick")(p)

        def reject(header, code):
            raise RuntimeError("rejected")
        p.add_to_history = reject
        brick.reset()
        brick.set_name("bad")
        with self.assertRaisesRegex(RuntimeError, "rejected"):
            brick.create()
        self.assertEqual(p.history.history, [])
        p.add_to_history = accept
        brick.reset()
        brick.set_name("good")
        brick.create()
        self.assertEqual(len(p.events), 1)
        self.assertNotIn("bad", p.events[0][2])
        self.assertIn("good", p.events[0][2])

    def test_setter_can_force_flush_and_execution_keeps_its_title(self):
        p = Provider()
        brick = generated_class("brick")(p)
        brick.reset()
        brick.set_name("seed", flush_cache="Custom")
        self.assertEqual(p.events[0][1], "Custom:0")
        self.assertIn("Brick.Reset()", p.events[0][2])
        brick.create()
        self.assertEqual(p.events[-1][1], "Create Brick:0")

    def test_disabling_history_still_executes_immediately(self):
        p = Provider()
        brick = generated_class("brick")(p)
        brick.set_save_history(False)
        brick.reset(flush_cache="Custom")
        brick.create(flush_cache=None)
        brick.create(flush_cache="Custom")
        self.assertEqual([e[0] for e in p.events], ["direct"] * 3)
        self.assertEqual([e[2] for e in p.events], ["Reset", "Create", "Create"])
        self.assertFalse(p.history.history)

    def test_queries_and_direct_calls_flush_before_dispatch(self):
        p = Provider()
        brick = generated_class("brick")(p)
        solid = generated_class("solid")(p)
        brick.reset()
        solid.set_fast_model_update(True, flush_cache="Before direct")
        self.assertEqual([e[0] for e in p.events], ["history", "direct"])
        brick.reset()
        component = generated_class("component")(p)
        self.assertTrue(component.does_exist("cell", flush_cache="Before query"))
        self.assertEqual([e[0] for e in p.events[-2:]], ["history", "query"])
        self.assertEqual(p.events[-2][1], "Before query:0")
        brick.reset()
        solid.set_fast_model_update(True, flush_cache=None)
        self.assertEqual(p.events[-1][0], "direct")
        self.assertTrue(p.history.history)

    def test_mapping_can_supply_a_preflush_title_for_direct_calls_and_queries(self):
        import types
        mapping = '''object = "Test"
[[methods]]
name = "Read"
return_type = "int"
flush_cache = "Before read"
[[methods]]
name = "Run"
record_history = false
flush_cache = "Before run"
'''
        module = types.ModuleType("py4cst.cst.wrappers.flush_test")
        module.__package__ = "py4cst.cst.wrappers"
        exec(WrapperGen(mapping).generate(), module.__dict__)
        p = Provider()
        wrapper = module.Test(p)
        p.history.cache_method("Brick", "Create")
        self.assertEqual(wrapper.read(), 7)
        self.assertEqual([e[0] for e in p.events], ["history", "query"])
        self.assertEqual(p.events[0][1], "Before read:0")
        p.history.cache_method("Brick", "Create")
        wrapper.run()
        self.assertEqual([e[0] for e in p.events[-2:]], ["history", "direct"])
        self.assertEqual(p.events[-2][1], "Before run:0")


    def test_empty_string_is_a_flush_title(self):
        p = Provider()
        brick = generated_class("brick")(p)
        brick.reset(flush_cache="")
        self.assertEqual(p.events[0][1], ":0")


    def test_flushing_an_empty_cache_adds_nothing(self):
        p = Provider()
        p.history.flush_cache("Batch")
        component = generated_class("component")(p)
        component.does_exist("cell", flush_cache="Batch")
        self.assertEqual([e[0] for e in p.events], ["query"])
        p.history.cache_method("Brick", "Create")
        p.history.flush_cache("Batch")
        self.assertEqual(p.events[-1][1], "Batch:0")


    def test_flush_cannot_be_passed_as_native_positional_argument(self):
        brick = generated_class("brick")(Provider())
        with self.assertRaises(TypeError):
            brick.create(False)
        with self.assertRaises(ValueError):
            WrapperGen('''object = "Test"
[[methods]]
name = "Go"
cache = true
args = [{name = "flush_cache", type = "bool"}]
''').generate()


if __name__ == "__main__":
    unittest.main()
