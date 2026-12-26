import os
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from py4cst import installation_util
from py4cst.cst import Project, VBATypeName


class NativeModeler:
    def __init__(self):
        self.vba = []
        self.history = []
        self.history_code = []

    def add_to_history(self, header, code):
        self.history.append(header)
        self.history_code.append(code)

    def _execute_vba_code(self, code):
        self.vba.append(code)
        return True


class NativeSchematic:
    def __init__(self, project):
        self.project = project
        self.vba = []

    def execute_vba_code(self, code):
        self.project.events.append("export")
        self.vba.append(code)


class NativeDesignEnvironment:
    def __init__(self, project):
        self.project = project
        self.active_name = project.filename()

    def active_project(self):
        return mock.Mock(filename=lambda: self.active_name)


class NativeProject:
    def __init__(self, message=""):
        self.modeler = NativeModeler()
        self.schematic = NativeSchematic(self)
        self.events = []
        self.design_environment = NativeDesignEnvironment(self)
        self.message = message

    def activate(self):
        self.events.append("activate")

    def filename(self):
        return "C:\\own.cst"

    def get_messages(self):
        return [{"text": self.message}]


class QuietMode:
    def __init__(self, quiet):
        self.quiet = quiet

    def is_in_quiet_mode(self):
        return self.quiet


class ProjectTests(unittest.TestCase):
    def make(self, message="", quiet=True):
        self.native = NativeProject(message)
        return Project(self.native, QuietMode(quiet))

    def test_rebuild_shows_message_box_only_outside_quiet_mode(self):
        for method, full in (("rebuild_on_parametric_change", False),
                             ("rebuild_fully_on_parametric_change", True)):
            for quiet in (True, False):
                with self.subTest(method=method, quiet=quiet):
                    getattr(self.make(quiet=quiet), method)()
                    self.assertIn(f"RebuildOnParametricChange({full}, {not quiet})",
                                  self.native.modeler.vba[-1])

    def test_image_export_runs_in_schematic(self):
        # The modeler doesn't know ExportImageToFile
        path = os.path.abspath("plot.png")
        self.make().export_image_to_file("plot.png", 800, 600)
        self.assertEqual(self.native.modeler.vba, [])
        self.assertEqual(self.native.schematic.vba, [
            f'sub main\nExportImageToFile("{path}", 800, 600)\nend sub'])
        self.assertEqual(self.native.events, ["export"])

    def test_clipboard_export_runs_in_schematic(self):
        self.make().export_image_to_clipboard(800, 600)
        self.assertEqual(self.native.modeler.vba, [])
        self.assertEqual(self.native.schematic.vba, [
            "sub main\nExportImageToClipboard(800, 600)\nend sub"])

    def test_image_export_shows_plot_of_inactive_project(self):
        project = self.make("1D Results\\S1,1")
        self.native.design_environment.active_name = "C:\\other.cst"
        with mock.patch.object(project, "select_tree_item",
                               side_effect=self.native.events.append):
            project.export_image_to_file("plot.png")
        self.assertEqual(self.native.events, ["activate", "1D Results\\S1,1", "export"])

    def test_macro_paths_are_returned(self):
        self.assertEqual(self.make("C:\\Macros").get_macro_path(), "C:\\Macros")
        self.assertEqual(self.make("C:\\Macros").get_macro_path_from_index(1), "C:\\Macros")
        self.assertIn("ReportInformation(GetMacroPathFromIndex(1)", self.native.modeler.vba[-1])
        self.assertEqual(self.make("2").get_number_of_macro_paths(), 2)

    def test_list_query_joins_the_array_in_vba(self):
        result = self.make("1.5;-2;3e-3").query_method_list("FarfieldPlot", "GetList", "radius")
        self.assertEqual(result, ["1.5", "-2", "3e-3"])
        self.assertIn('r = FarfieldPlot.GetList("radius")', self.native.modeler.vba[-1])
        self.assertIn("ReportInformation(s)", self.native.modeler.vba[-1])
        self.assertEqual(self.make("").query_method_list("FarfieldPlot", "GetList", "radius"), [])


    def test_quotes_in_text_arguments_are_escaped(self):
        project = self.make('text')
        escaped = '"say {0}hi{0}"'.format('"'*2)
        project.invoke_function("F", 'say "hi"')
        self.assertIn(f"F({escaped})", self.native.modeler.vba[-1])
        project.invoke_method("Obj", "M", 'say "hi"', 1, True)
        self.assertIn(f"Obj.M({escaped}, 1, True)", self.native.modeler.vba[-1])
        project.query_method_t("Obj", "M", VBATypeName.String, 'say "hi"')
        self.assertIn(f"r = Obj.M({escaped})", self.native.modeler.vba[-1])
        generator = project.get_history_list_generator()
        generator.invoke_method("Obj", "M", 'say "hi"', 2)
        self.assertEqual(self.native.modeler.history_code[-1], f"Obj.M({escaped}, 2)")

    def test_text_with_commas_survives_multi_value_queries(self):
        V = VBATypeName
        for call in (lambda p: p.query_function_t("F", V.Boolean, V.String, 3, V.Double),
                     lambda p: p.query_method_t("Obj", "F", V.Boolean, V.String, 3, V.Double)):
            project = self.make()
            # Answer like CST: join the values with whatever separator the code asked for.
            def answer(code, native=self.native):
                separator = re.search(r'ReportInformation\(r & "(.*?)" & var0', code).group(1)
                native.message = separator.join(["True", "a, b", "1.5"])
                return True
            self.native.modeler._execute_vba_code = answer
            self.assertEqual(call(project), (True, "a, b", 1.5))

    def test_lock_works_with_and_without_flag(self):
        project = self.make()
        for args, expected in (((), True), ((True,), True), ((False,), False)):
            project.lock(*args)
            self.assertIn(f"SetLock({expected})", self.native.modeler.vba[-1])


class HistoryTitleTests(unittest.TestCase):
    def test_new_project_objects_never_repeat_a_title(self):
        native = NativeProject()
        for _ in range(3):
            generator = Project(native, QuietMode(True)).get_history_list_generator()
            generator.cache_method("Brick", "Create")
            generator.flush_cache("Create Brick")
            generator.invoke_method("Component", "New", "cell")
        titles = native.modeler.history
        self.assertEqual(len(set(titles)), 6)
        for title in titles[::2]:
            self.assertRegex(title, r"^Create Brick:0 \[[0-9a-f]{6}\]$")
        for title in titles[1::2]:
            self.assertRegex(title, r"^Component\.New:0 \[[0-9a-f]{6}\]$")

    def test_one_project_object_keeps_its_id_and_counts_up(self):
        native = NativeProject()
        generator = Project(native, QuietMode(True)).get_history_list_generator()
        for _ in range(2):
            generator.cache_method("Brick", "Create")
            generator.flush_cache("Create Brick")
        first, second = native.modeler.history
        self.assertEqual(first.replace(":0 ", ":1 "), second)


class InstallationTests(unittest.TestCase):
    def test_folders_without_plain_version_are_ignored(self):
        with tempfile.TemporaryDirectory() as root:
            for name in ("CST Studio Suite 2023", "CST Studio Suite 2024",
                         "CST Studio Suite 2025 SP1", "CST Studio Suite Docs", "Other"):
                Path(root, name).mkdir()
            with mock.patch.object(installation_util, "get_win_install_parent_path",
                                   return_value=root):
                self.assertEqual(sorted(installation_util.find_win_installed_versions()),
                                 [2023, 2024])
                self.assertEqual(installation_util.get_win_latest_installed_version(), 2024)


if __name__ == "__main__":
    unittest.main()
