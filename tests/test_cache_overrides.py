import inspect
import unittest
from test_geometry_history import ROOT, Provider, generated_class
from tools.generate_vba_wrappers import check_toml, vba_name_to_python


class CacheOverrideTests(unittest.TestCase):
    def test_all_defaults_follow_mappings(self):
        for path in (ROOT / "vba_mappings").glob("*.toml"):
            cls = generated_class(path.stem)
            for m in check_toml(path.read_text()).get("methods", []):
                py = m.get("py_name", vba_name_to_python(m["name"]))
                with self.subTest(wrapper=path.stem, method=py):
                    parameter = inspect.signature(getattr(cls, py)).parameters["cache"]
                    self.assertEqual(parameter.kind, inspect.Parameter.KEYWORD_ONLY)
                    self.assertEqual(parameter.default, m.get("cache", False))

    def test_cached_setter_can_record_immediately(self):
        p = Provider()
        brick = generated_class("brick")(p)
        brick.set_name("Cell", cache=False)
        self.assertEqual(p.events[0][0], "history")
        self.assertIn('Brick.Name("Cell")', p.events[0][2])
        self.assertFalse(p.history.history)

    def test_immediate_command_can_join_a_batch(self):
        p = Provider()
        component = generated_class("component")(p)
        component.create("cell", cache=True)
        self.assertEqual(p.events, [])
        p.history.flush_cache("Components")
        self.assertIn('Component.New("cell")', p.events[0][2])
        component.create("other", cache=True, flush_cache="Other component")
        self.assertEqual(p.events[-1][1], "Other component:0")

    def test_invalid_caching_does_not_flush_or_dispatch(self):
        p = Provider()
        brick = generated_class("brick")(p)
        brick.reset()
        for wrapper, method, args in [("component", "does_exist", ("cell",)),
                                      ("hf_solver", "start", ())]:
            with self.assertRaises(ValueError):
                getattr(generated_class(wrapper)(p), method)(*args, cache=True, flush_cache="No")
        self.assertEqual(p.events, [])
        self.assertTrue(p.history.history)

    def test_immediate_execution_preflushes_pending_setters(self):
        p = Provider()
        brick = generated_class("brick")(p)
        brick.reset()
        brick.create(cache=False, flush_cache="Settings")
        self.assertEqual([e[1] for e in p.events], ["Settings:0", "Brick.Create:0"])
        self.assertFalse(p.history.history)

    def test_history_disabled_keeps_both_choices_direct(self):
        p = Provider()
        brick = generated_class("brick")(p)
        brick.set_save_history(False)
        brick.set_name("a", cache=True)
        brick.set_name("b", cache=False)
        self.assertEqual([e[0] for e in p.events], ["direct", "direct"])
        self.assertFalse(p.history.history)


if __name__ == "__main__":
    unittest.main()
