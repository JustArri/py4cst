import os
from pathlib import Path
import re
import sys
import tempfile
import types
import unittest
from unittest import mock
import warnings

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from py4cst import installation_util, material_library
from py4cst.cst import Project, ResultModule, Results, VBATypeName


class NativeModeler:
    def __init__(self):
        self.vba = []
        self.history = []
        self.history_code = []
        self.answer = ""

    def add_to_history(self, header, code):
        self.history.append(header)
        self.history_code.append(code)

    def _execute_vba_code(self, code):
        self.vba.append(code)
        # Answer like CST does: write the text into the file the code opens
        path = re.search(r'Open "(.*?)" For Binary', code)
        if path is not None:
            Path(path.group(1)).write_bytes(self.answer.encode("utf-16-le"))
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
        self.model3d = NativeModeler()
        self.schematic = NativeSchematic(self)
        self.events = []
        self.design_environment = NativeDesignEnvironment(self)
        self.model3d.answer = message

    def activate(self):
        self.events.append("activate")

    def filename(self):
        return "C:\\own.cst"

    def get_messages(self):
        raise AssertionError("The message log is slow and must not be used")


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
                                  self.native.model3d.vba[-1])

    def test_solver_type_is_recorded_in_the_history(self):
        for solver_type in (Project.SolverType.HF_FREQUENCY_DOMAIN, "HF Frequency Domain"):
            self.make().set_solver_type(solver_type)
            self.assertEqual(self.native.model3d.history_code,
                             ['ChangeSolverType("HF Frequency Domain")'])
            self.assertEqual(self.native.model3d.vba, [])

    def test_image_export_runs_in_schematic(self):
        # The modeler doesn't know ExportImageToFile
        path = os.path.abspath("plot.png")
        self.make().export_image_to_file("plot.png", 800, 600)
        self.assertEqual(self.native.model3d.vba, [])
        self.assertEqual(self.native.schematic.vba, [
            f'sub main\nExportImageToFile("{path}", 800, 600)\nend sub'])
        self.assertEqual(self.native.events, ["export"])

    def test_clipboard_export_runs_in_schematic(self):
        self.make().export_image_to_clipboard(800, 600)
        self.assertEqual(self.native.model3d.vba, [])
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
        self.assertIn("py4cst_text = GetMacroPathFromIndex(1)", self.native.model3d.vba[-1])
        self.assertEqual(self.make("2").get_number_of_macro_paths(), 2)

    def test_list_query_joins_the_array_in_vba(self):
        result = self.make("1.5;-2;3e-3").query_method_list("FarfieldPlot", "GetList", "radius")
        self.assertEqual(result, ["1.5", "-2", "3e-3"])
        self.assertIn('r = FarfieldPlot.GetList("radius")', self.native.model3d.vba[-1])
        self.assertIn("py4cst_text = s &", self.native.model3d.vba[-1])
        self.assertEqual(self.make("").query_method_list("FarfieldPlot", "GetList", "radius"), [])


    def test_quotes_in_text_arguments_are_escaped(self):
        project = self.make('text')
        escaped = '"say {0}hi{0}"'.format('"'*2)
        project.invoke_function("F", 'say "hi"')
        self.assertIn(f"F({escaped})", self.native.model3d.vba[-1])
        project.invoke_method("Obj", "M", 'say "hi"', 1, True)
        self.assertIn(f"Obj.M({escaped}, 1, True)", self.native.model3d.vba[-1])
        project.query_method_t("Obj", "M", VBATypeName.String, 'say "hi"')
        self.assertIn(f"r = Obj.M({escaped})", self.native.model3d.vba[-1])
        generator = project.get_history_list_generator()
        generator.invoke_method("Obj", "M", 'say "hi"', 2)
        self.assertEqual(self.native.model3d.history_code[-1], f"Obj.M({escaped}, 2)")

    def test_text_with_commas_survives_multi_value_queries(self):
        V = VBATypeName
        for call in (lambda p: p.query_function_t("F", V.Boolean, V.String, 3, V.Double),
                     lambda p: p.query_method_t("Obj", "F", V.Boolean, V.String, 3, V.Double)):
            project = self.make()
            # Answer like CST: join the values with whatever separator the code asked for.
            native, execute = self.native.model3d, self.native.model3d._execute_vba_code
            def answer(code, native=native, execute=execute):
                separator = re.search(r'py4cst_text = r & "(.*?)" & var0', code).group(1)
                native.answer = separator.join(["True", "a, b", "1.5"])
                return execute(code)
            native._execute_vba_code = answer
            self.assertEqual(call(project), (True, "a, b", 1.5))

    def test_text_is_returned_unchanged(self):
        for text in ("", " a \r\n b ", 'say "hi"', "a" * 100000):
            self.assertEqual(self.make(text).query_function("F"), text)

    def test_result_file_is_removed(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(tempfile, "tempdir", folder):
            project = self.make("1")
            self.assertEqual(project.query_vba("1"), "1")
            self.assertEqual(os.listdir(folder), [])
            self.native.model3d._execute_vba_code = mock.Mock(side_effect=RuntimeError("CST error"))
            with self.assertRaises(RuntimeError):
                project.query_vba("missing")
            self.assertEqual(os.listdir(folder), [])

    def test_commands_offered_by_cst_are_called_directly(self):
        class Dim:
            value = None
        def get_values(name, x, y):
            x.value, y.value = 2.5, name
            return True
        project, native = self.make(), self.native.model3d
        native.GetName = lambda index: f"name {index}"
        native.Solid = types.SimpleNamespace(
            GetInt=lambda: 3, GetFloat=lambda: 0.1, GetWhole=lambda: 6.0, IsOff=lambda: False,
            GetNothing=lambda: None, GetList=lambda kind: (1.5, 2.0), GetValues=get_values)
        V = VBATypeName
        self.assertEqual(project.query_function("GetName", 2), "name 2")
        for name, text in (("GetInt", "3"), ("GetFloat", "0.1"), ("GetWhole", "6"),
                           ("IsOff", "False"), ("GetNothing", "")):
            self.assertEqual(project.query_method("Solid", name), text)
        self.assertEqual(project.query_method_list("Solid", "GetList", "radius"), ["1.5", "2"])
        with mock.patch.dict(sys.modules, {"cst": mock.Mock(), "cst.interface": mock.Mock(Dim=Dim)}):
            self.assertEqual(project.query_method_t(
                "Solid", "GetValues", V.Boolean, "a", V.Double, V.String), (True, 2.5, "a"))
        self.assertEqual(native.vba, [])
        # Unknown to Python: VBA is asked instead
        native.answer = "7"
        self.assertEqual(project.query_method("Solid", "GetOther"), "7")
        self.assertIn("py4cst_text = Solid.GetOther()", native.vba[-1])

    def test_unset_outputs_of_direct_calls_are_zero_like_in_vba(self):
        class Dim:
            value = None
        project, V = self.make(), VBATypeName
        self.native.model3d.Solid = types.SimpleNamespace(GetValues=lambda *args: False)
        with mock.patch.dict(sys.modules, {"cst": mock.Mock(), "cst.interface": mock.Mock(Dim=Dim)}):
            self.assertEqual(project.query_method_t(
                "Solid", "GetValues", V.Boolean, V.Double, V.String, V.Long, V.Boolean),
                (False, 0, "", 0, False))

    def test_commands_refused_as_direct_calls_run_in_vba(self):
        project, native = self.make("True"), self.native.model3d
        refuse = mock.Mock(side_effect=RuntimeError(
            "... if you call `cst.interface.Model3D.allow_history_commands()` beforehand"))
        native.Solid, native.F = types.SimpleNamespace(M=refuse), refuse
        self.assertEqual(project.query_method("Solid", "M", 1), "True")
        self.assertIn("py4cst_text = Solid.M(1)", native.vba[-1])
        self.assertEqual(project.query_function("F"), "True")
        self.assertEqual(project.query_method_list("Solid", "M"), ["True"])
        with mock.patch.dict(sys.modules, {"cst": mock.Mock(), "cst.interface": mock.Mock()}):
            self.assertEqual(project.query_method_t("Solid", "M", VBATypeName.Boolean), (True,))
        self.assertEqual(len(native.vba), 4)

    def test_errors_of_direct_calls_are_not_repeated_in_vba(self):
        project, native = self.make(), self.native.model3d
        def fail():
            raise AttributeError("raised by the command itself")
        native.Solid = types.SimpleNamespace(Start=mock.Mock(side_effect=fail))
        with self.assertRaises(AttributeError):
            project.query_method("Solid", "Start")
        native.Solid.Start.assert_called_once_with()
        self.assertEqual(native.vba, [])

    def test_read_values_keep_all_characters(self):
        project, native = self.make("\u03a9 \u0159 \u4e2d"), self.native.model3d
        self.assertEqual(project.query_vba("x"), "\u03a9 \u0159 \u4e2d")

    @unittest.skipUnless(os.name == "nt", "Windows code page")
    def test_characters_unknown_to_cst_are_reported(self):
        project, native = self.make(), self.native.model3d
        modeler, text = project.get_modeler(), "Component.New \"\u4e2d\uac00\""
        for send in (lambda: modeler.run_vba(text), lambda: modeler.add_to_history("a", text),
                     lambda: modeler.add_to_history("\u4e2d\uac00", "x")):
            with self.assertRaisesRegex(ValueError, "code page"):
                send()
        native.F = mock.Mock()
        with self.assertRaisesRegex(ValueError, "code page"):
            project.query_function("F", "\u4e2d\uac00")
        native.F.assert_not_called()
        self.assertEqual((native.vba, native.history), ([], []))

    def test_objects_with_own_state_are_only_used_in_vba(self):
        project, native = self.make("7"), self.native.model3d
        for name in ("Curve", "FloquetPort", "LumpedElement", "Optimizer", "EigenmodeSolver", "Other"):
            setattr(native, name, mock.Mock())
            self.assertEqual(project.query_method(name, "GetNext"), "7")
            self.assertEqual(getattr(native, name).mock_calls, [])
        for name in ("GetSelectedTreeItem", "GetNextSelectedTreeItem"):
            setattr(native, name, mock.Mock())
            self.assertEqual(project.query_function(name), "7")
            getattr(native, name).assert_not_called()

    def test_lock_works_with_and_without_flag(self):
        project = self.make()
        for args, expected in (((), True), ((True,), True), ((False,), False)):
            project.lock(*args)
            self.assertIn(f"SetLock({expected})", self.native.model3d.vba[-1])


class HistoryTitleTests(unittest.TestCase):
    def test_new_project_objects_never_repeat_a_title(self):
        native = NativeProject()
        for _ in range(3):
            generator = Project(native, QuietMode(True)).get_history_list_generator()
            generator.cache_method("Brick", "Create")
            generator.flush_cache("Create Brick")
            generator.invoke_method("Component", "New", "cell")
        titles = native.model3d.history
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
        first, second = native.model3d.history
        self.assertEqual(first.replace(":0 ", ":1 "), second)


class ModelerTests(unittest.TestCase):
    def test_modeler_comes_from_model3d(self):
        native = NativeProject()  # has no "modeler", which CST deprecated
        self.assertIs(Project(native, QuietMode(True)).get_modeler().native_obj, native.model3d)
        native.model3d = None
        self.assertIsNone(Project(native, QuietMode(True)).get_modeler())


class ResultModuleTests(unittest.TestCase):
    def test_tree_item_filter_uses_the_value_cst_accepts(self):
        native = mock.Mock()
        module = ResultModule(native)
        for item_filter in (ResultModule.ItemFilter.ZERO_D_ONE_D, "0D/1D"):
            module.get_tree_items(item_filter)
            native.get_tree_items.assert_called_with("0D/1D")


class ArchiveTests(unittest.TestCase):
    def test_archive_is_sent_to_the_schematic(self):
        native = NativeProject()
        Project(native, QuietMode(True)).store_in_archive("a.cst", keep_farfield_data=False)
        self.assertEqual(native.model3d.vba, [])
        self.assertEqual(native.schematic.vba, [
            f'sub main\nStoreInArchive("{os.path.abspath("a.cst")}", True, True, False, False)'
            '\nend sub'])


class InstallationTests(unittest.TestCase):
    def test_folders_without_plain_version_are_ignored(self):
        with tempfile.TemporaryDirectory() as root:
            for name in ("CST Studio Suite 2023", "CST Studio Suite 2024",
                         "CST Studio Suite 2025 SP1", "CST Studio Suite Docs", "Other"):
                Path(root, name).mkdir()
            with mock.patch.object(installation_util, "get_win_install_parent_paths",
                                   return_value=(root,)):
                self.assertEqual(sorted(installation_util.find_win_installed_versions()),
                                 [2023, 2024])
                self.assertEqual(installation_util.get_win_latest_installed_version(), 2024)

    def make_installations(self, *installations):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        parents = tuple(str(Path(root.name, name)) for name in ("x86", "x64", "missing"))
        for parent, version, pythons in installations:
            amd64 = Path(root.name, parent, f"CST Studio Suite {version}", "AMD64")
            (amd64 / "python_cst_libraries").mkdir(parents=True)
            for python in pythons:
                (amd64 / f"_cst_interface.cp{python}-win_amd64.pyd").touch()
        patcher = mock.patch.object(
            installation_util, "get_win_install_parent_paths", return_value=parents)
        patcher.start()
        self.addCleanup(patcher.stop)
        return parents

    def setUp(self):
        # The CST tests may have loaded the real library before
        patcher = mock.patch.dict(sys.modules)
        patcher.start()
        self.addCleanup(patcher.stop)
        for name in [n for n in sys.modules if n.split(".")[0] == "cst"]:
            del sys.modules[name]

    def loaded_path(self, version=None):
        with mock.patch.object(sys, "path", []):
            installation_util.load_win_cst_python_lib(version)
            return sys.path

    def test_both_program_files_folders_are_searched(self):
        self.assertEqual(
            [Path(path).name for path in installation_util.get_win_install_parent_paths()],
            ["Program Files (x86)", "Program Files"])

    def test_versions_and_materials_are_found_in_both_folders(self):
        x86, x64, _ = self.make_installations(
            ("x86", 2024, ()), ("x64", 2027, ()), ("x64", 2024, ()))
        self.assertEqual(installation_util.find_win_installed_versions(), (2024, 2027))
        self.assertEqual(installation_util.get_win_latest_installed_version(), 2027)
        for version, parent in ((2024, x86), (2027, x64), (2023, x86)):
            path = os.path.join(parent, f"CST Studio Suite {version}")
            self.assertEqual(installation_util.get_win_install_path(version), path)
            self.assertEqual(
                material_library.get_default_win_material_path(version, "FR-4 (lossy)"),
                os.path.join(path, "Library", "Materials", "FR-4 (lossy).mtd"))

    def make_project(self, content):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        if content is not None:
            Path(root.name, "p.x", "Model").mkdir(parents=True)
            Path(root.name, "p.x", "Model", "Model.prj").write_text(content, encoding="utf-8")
        return str(Path(root.name, "p.x.cst"))

    def make_project_of(self, version):
        return self.make_project(
            f"""{{"ProjectVersion": "'# MWS Version: Version {version}.5 - Jun 14 2024 -"}}""")

    def test_project_version_is_read_from_the_project_folder(self):
        self.assertEqual(installation_util.get_project_version(self.make_project_of(2024)), 2024)
        self.assertEqual(installation_util.get_project_version(self.make_project(
            """{"ProjectVersion": "'# DS: Version 2027.01 - Nov 02 2026"}""")), 2027)
        for content in (None, "", "no json", "[]", "{}", '{"ProjectVersion": null}',
                        '{"ProjectVersion": "unknown"}'):
            with self.subTest(content=content):
                self.assertIsNone(installation_util.get_project_version(self.make_project(content)))

    def test_results_use_the_version_that_fits_the_project(self):
        self.make_installations(
            ("x86", 2024, ("39", "310", "311")),
            ("x64", 2027, ("310", "311", "312", "313", "314")))
        for python, project, version in (
                ((3, 11), 2024, 2024), ((3, 11), 2023, 2024), ((3, 11), 2026, 2027),
                ((3, 11), 2027, 2027), ((3, 11), 2028, 2027), ((3, 9), 2024, 2024),
                ((3, 9), 2027, 2024), ((3, 14), 2024, 2027), ((3, 11), None, 2027)):
            path = self.make_project(None) if project is None else self.make_project_of(project)
            with self.subTest(python=python, project=project), \
                    mock.patch.object(sys, "version_info", python):
                self.assertEqual(installation_util.get_win_version_for_results(path), version)

    def load_fake_cst(self, install_dir):
        cst, results = types.ModuleType("cst"), types.ModuleType("cst.results")
        cst.__file__ = os.path.join(install_dir, "AMD64", "python_cst_libraries", "cst", "__init__.py")
        cst.results, results.ProjectFile = results, mock.Mock()
        sys.modules.update({"cst": cst, "cst.results": results})

    def test_results_choose_the_version_only_if_none_is_given_or_loaded(self):
        x86, x64, _ = self.make_installations(("x86", 2024, ("311",)), ("x64", 2027, ("311",)))
        project = self.make_project_of(2024)
        load = mock.patch.object(installation_util, "load_win_cst_python_lib",
            side_effect=lambda version: self.load_fake_cst(x86))
        with mock.patch.object(sys, "version_info", (3, 11)), load as loader:
            Results(project)
            loader.assert_called_once_with(2024)
            loader.reset_mock()
            Results(project)
            loader.assert_not_called()
            Results(project, 2027)
            loader.assert_called_once_with(2027)

    def test_a_loaded_version_is_kept_with_a_warning(self):
        x86, x64, _ = self.make_installations(("x86", 2024, ()), ("x64", 2027, ()))
        self.load_fake_cst(os.path.join(x86, "CST Studio Suite 2024"))
        with self.assertWarnsRegex(UserWarning, "already loaded"):
            self.assertEqual(self.loaded_path(2027), [])
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            self.assertEqual(len(self.loaded_path(2024)), 1)

    def test_default_is_newest_version_that_supports_running_python(self):
        x86, x64, _ = self.make_installations(
            ("x86", 2023, ("39",)), ("x86", 2024, ("39", "310", "311")),
            ("x64", 2027, ("310", "311", "312", "313", "314")))
        for python, version, parent in (
                ((3, 9), 2024, x86), ((3, 11), 2027, x64), ((3, 14), 2027, x64),
                ((3, 1), 2027, x64), ((3, 15), 2027, x64)):
            with self.subTest(python=python), \
                    mock.patch.object(sys, "version_info", python):
                self.assertEqual(installation_util.get_win_default_version(), version)
                self.assertEqual(self.loaded_path(), [os.path.join(
                    parent, f"CST Studio Suite {version}", "AMD64", "python_cst_libraries")])

    def test_requested_version_overrides_default(self):
        x86, x64, _ = self.make_installations(("x86", 2024, ()), ("x64", 2027, ()))
        for version, parent in ((2024, x86), (2027, x64)):
            self.assertEqual(self.loaded_path(version), [os.path.join(
                parent, f"CST Studio Suite {version}", "AMD64", "python_cst_libraries")])

    def test_missing_installation_is_reported(self):
        self.make_installations()
        self.assertEqual(installation_util.find_win_installed_versions(), ())
        with self.assertRaisesRegex(RuntimeError, "No CST Studio Suite installation"):
            self.loaded_path()


if __name__ == "__main__":
    unittest.main()
