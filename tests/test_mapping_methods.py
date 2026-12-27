"""Values, names and return values of individual mapped methods."""
import ast
import math
import os
import unittest
import warnings
from test_geometry_history import ROOT, Provider, Solid, generated_class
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

    def test_monitor_subvolume_is_sent_as_ranges(self):
        self.assertEqual(self.cached_args("monitor", "set_subvolume", (1, 2, 3), (4, 5, 6)),
                         ("SetSubvolume", [1, 4, 2, 5, 3, 6]))

    def test_mesh_adaption_methods_are_all_reachable(self):
        for method, args, native in (
                ("set_cell_increase_factor", (0.5,), "CellIncreaseFactor"),
                ("add_1d_result_stop_criterion", ("r", 0.1, 2), "Add1DResultStopCriterion"),
                ("set_linear_growth_limitation", (30,), "SetLinearGrowthLimitation"),
                ("set_enable_linear_growth_limitation", (True,), "EnableLinearGrowthLimitation")):
            with self.subTest(method=method):
                self.assertEqual(self.cached_args("mesh_adaption_3d", method, *args)[0], native)

    def test_commands_send_all_arguments_cst_requires(self):
        xyz, uvw = (1.0, 2.0, 3.0), (4.0, 5.0, 6.0)
        for wrapper, method, args, obj, native, sent in (
                ("wire", "set_mesh_extendwidth", ("w", xyz), "Wire", "SetMeshExtendwidth", ("w", *xyz)),
                ("wire", "set_mesh_refinement", ("w", True, 2.0), "Wire", "SetMeshRefinement", ("w", True, 2.0)),
                ("wire", "activate_mesh_refinement", ("w", 2.0), "Wire", "SetMeshRefinement", ("w", True, 2.0)),
                ("wire", "deactivate_mesh_refinement", ("w",), "Wire", "SetMeshRefinement", ("w", False, 1.0)),
                ("wire", "set_mesh_volume_refinement", ("w", True, 2.0), "Wire", "SetMeshVolumeRefinement", ("w", True, 2.0)),
                ("wire", "activate_mesh_volume_refinement", ("w", 2.0), "Wire", "SetMeshVolumeRefinement", ("w", True, 2.0)),
                ("wire", "deactivate_mesh_volume_refinement", ("w",), "Wire", "SetMeshVolumeRefinement", ("w", False, 1.0)),
                ("wire", "set_use_for_simulation", ("w",), "Wire", "SetUseForSimulation", ("w", True)),
                ("curve", "delete_curve_item_segment", ("c", "i", 1), "Curve", "DeleteCurveItemSegment", ("c", "i", 1)),
                ("floquet_port", "set_dialog_phi_rad", (math.pi / 6,), "FloquetPort", "SetDialogPhi", (30.0,)),
                ("floquet_port", "set_polarization_independent_of_phi_rad", (math.pi / 6,),
                 "FloquetPort", "SetPolarizationIndependentOfScanAnglePhi", (30.0, True)),
                ("discrete_port", "delete", (1,), "Port", "Delete", (1,)),
                ("port", "add_mode_line_by_point", (1, xyz, uvw), "Port", "AddModeLineByPoint", (1, *xyz, *uvw, False)),
                ("monitor", "export", ("1", "f.nfs", True), "Monitor", "Export", ("nfs", "1", "f.nfs", True)),
                ("optimizer", "set_accuracy", (0.01,), "Optimizer", "SetAccuracy", (0.01,)),
                ("fd_solver", "consider_sweep_s_param", (1, 2, 3, 4), "FDSolver", "SweepConsiderSPar", (1, 2, 3, 4)),
                ("anchorpoint", "define", ("a", xyz, uvw, xyz), "Anchorpoint", "Define", ("a", False, *xyz, *uvw, *xyz))):
            with self.subTest(wrapper=wrapper, method=method):
                p = Provider()
                getattr(generated_class(wrapper)(p), method)(*args, cache=True, flush_cache=None)
                item = p.history.history[-1]
                self.assertEqual((item.object_name, item.method_name), (obj, native))
                self.assertEqual(len(item.method_args), len(sent))
                for actual, expected in zip(item.method_args, sent):
                    if isinstance(expected, float):
                        self.assertAlmostEqual(actual, expected)
                    else:
                        self.assertEqual(actual, expected)

    def test_optimizer_settings_send_the_value_before_the_optimizer(self):
        for method, native, value in (
                ("set_generation_size", "SetGenerationSize", 20),
                ("set_max_number_of_iterations", "SetMaxIt", 20),
                ("set_initial_distribution", "SetInitialDistribution", "Latin_Hyper_Cube"),
                ("set_goal_function_level", "SetGoalFunctionLevel", 0.1),
                ("set_mutation_rate", "SetMutaionRate", 50),
                ("set_use_max_number_of_evaluations", "SetUseMaxEval", True),
                ("set_max_number_of_evaluations", "SetMaxEval", 30),
                ("set_use_pre_def_point_in_init_distribution",
                 "SetUsePreDefPointInInitDistribution", False),
                ("set_domain_accuracy", "SetDomainAccuracy", 0.02),
                ("set_sigma", "SetSigma", 0.4)):
            with self.subTest(method=method):
                self.assertEqual(self.cached_args("optimizer", method, "CMAES", value),
                                 (native, [value, "CMAES"]))
        optimizer = generated_class("optimizer")
        self.assertEqual(
            self.cached_args("optimizer", "set_initial_distribution",
                             optimizer.OptimizerType.PARTICLE_SWARM,
                             optimizer.DistributionType.LATIN_HYPER_CUBE)[1],
            ["Latin_Hyper_Cube", "Particle_Swarm"])

    def test_eigenmode_frequency_target_is_always_active(self):
        for args, sent in (((1.3,), [True, 1.3]), ((0.0,), [True, 0.0]), ((None,), [True, 0.0])):
            with self.subTest(args=args):
                self.assertEqual(self.cached_args("eigenmode_solver", "set_frequency_target", *args),
                                 ("SetFrequencyTarget", sent))
        # The flag of this one asks for the default frequency
        for args, sent in (((1.3,), [False, 1.3]), ((None,), [True, 0.0])):
            self.assertEqual(
                self.cached_args("eigenmode_solver", "set_material_evaluation_frequency", *args),
                ("SetMaterialEvaluationFrequency", sent))

    def test_lower_bound_for_q_is_active_when_a_value_is_given(self):
        for q_min, sent in ((100, [True, 100]), (None, [False, 0.0])):
            self.assertEqual(self.cached_args("eigenmode_solver", "set_lower_bound_for_q", q_min),
                             ("SetLowerBoundForQ", sent))

    def test_field_source_phase_is_sent_in_degrees(self):
        for phasor, amplitude, phase in ((-1, 1, 180), (2j, 2, 90), (1 - 1j, math.sqrt(2), -45)):
            name, args = self.cached_args(
                "asymptotic_solver", "set_field_source_phasor", "s", complex(phasor))
            self.assertEqual((name, args[0]), ("SetFieldSourcePhasor", "s"))
            self.assertAlmostEqual(args[1], amplitude)
            self.assertAlmostEqual(args[2], phase)

    def test_results_of_commands_are_returned(self):
        for wrapper, method, args, text, result in (
                ("hf_solver", "start", (), "1", True), ("hf_solver", "start", (), "0", False),
                ("fd_solver", "start", (), "1", True), ("fd_solver", "start", (), "0", False),
                ("eigenmode_solver", "start", (), "1", True),
                ("eigenmode_solver", "start", (), "0", False),
                ("fd_solver", "update_interpolation_settings", ("1D Results",), "OK", "OK"),
                ("lumped_element", "start_name_iteration", (), "2", 2),
                ("curve", "start_curve_name_iteration", ("all",), "2", 2)):
            with self.subTest(wrapper=wrapper, method=method, text=text):
                p = QueryProvider(text)
                value = getattr(generated_class(wrapper)(p), method)(*args)
                self.assertEqual((value, type(value)), (result, type(result)))

    def test_material_values_are_returned(self):
        # CST gives no return value here, only the output arguments
        for names, values, result in (
                (("epsilon", "mu", "el_sigma", "mag_sigma", "color_rgb", "thermal_conductivity"),
                 (1.0, 2.0, 3.0), (1.0, 2.0, 3.0)),
                (("rho", "dynamic_viscosity", "emissivity", "specific_heat", "heat_capacity",
                  "blood_flow", "metabolic_rate", "voxel_convection"), (4.0,), 4.0)):
            for name in names:
                with self.subTest(name=name):
                    material = generated_class("material")(QueryProvider(values=values))
                    self.assertEqual(getattr(material, f"get_{name}")("m"), result)

    def test_answers_with_other_names_than_the_settings(self):
        for wrapper, method, args, text, value in (
                ("monitor", "get_monitor_type_from_index", (0,), "E-Field 3D", "Efield"),
                ("monitor", "get_monitor_type_from_index", (0,), "H-Field 2D", "Hfield"),
                ("monitor", "get_monitor_type_from_index", (0,), "Powerflow 3D", "Powerflow"),
                ("monitor", "get_monitor_type_from_index", (0,), "Conduction Current Density 3D",
                 "Current"),
                ("monitor", "get_monitor_type_from_index", (0,), "Loss density 3D", "Powerloss"),
                ("monitor", "get_monitor_type_from_index", (0,), "E-Energy 3D", "Eenergy"),
                ("monitor", "get_monitor_type_from_index", (0,), "H-Energy 3D", "Henergy"),
                ("monitor", "get_monitor_type_from_index", (0,), "Farfield", "Farfield"),
                ("monitor", "get_monitor_type_from_index", (0,), "Fieldsource", "Fieldsource"),
                ("monitor", "get_monitor_type_from_index", (0,), "Space Charge 3D", "Spacecharge"),
                ("monitor", "get_monitor_type_from_index", (0,), "Particle Current Density 2D",
                 "Particlecurrentdensity"),
                ("monitor", "get_monitor_domain_from_index", (0,), "Frequency", "frequency"),
                ("monitor", "get_monitor_domain_from_index", (0,), "Time", "time"),
                ("boundary", "get_thermal_symmetry_x", (), "symmetric", "adiabatic"),
                ("boundary", "get_thermal_symmetry_y", (), "anti-symmetric", "isothermal"),
                ("boundary", "get_thermal_symmetry_z", (), "none", "none"),
                ("material", "get_type_of_material", ("m",), "Lossy metal", "Lossy Metal"),
                ("material", "get_type_of_background_material", (), "Lossy metal", "Lossy Metal"),
                ("material", "get_type_of_material", ("m",), "Normal", "Normal")):
            with self.subTest(method=method, text=text):
                result = getattr(generated_class(wrapper)(QueryProvider(text)), method)(*args)
                self.assertEqual(result.value, value)

    def test_unit_cell_scan_direction(self):
        for number, direction in ((1, "outward"), (-1, "inward"), (0, None)):
            boundary = generated_class("boundary")(QueryProvider(values=(30.0, 40.0, number)))
            theta, phi, result = boundary.get_unit_cell_scan_angle()
            self.assertEqual((theta, phi, result and result.value), (30.0, 40.0, direction))

    def test_switches_answered_with_numbers(self):
        for method in ("is_fpba_used", "is_fpba_gap_detection_active"):
            for text, result in (("0", False), ("1", True), ("False", False), ("True", True)):
                mesh = generated_class("mesh")(QueryProvider(text))
                self.assertIs(getattr(mesh, method)(), result)

    def test_output_arguments_have_the_type_cst_expects(self):
        types = []
        p = QueryProvider(values=(True, "TE", 1, 2))
        p.query_method_t = lambda obj, method, ret, *args: types.append(
            [str(getattr(a, "value", a)) for a in args]) or p.values
        self.assertEqual(generated_class("floquet_port")(p).get_mode(), ("TE", 1, 2))
        generated_class("fd_solver")(p).get_rcs_sweep_properties()
        self.assertEqual([t.count("Long") for t in types], [2, 2])
        self.assertNotIn("Integer", types[0] + types[1])

    def test_recorded_fixpoint_returns_its_id(self):
        args = ((True, False, True), "Endpoint", "c:a", 1, 0, 0)
        command = 'Mesh.AddAutomeshFixpointFromId(True, False, True, "Endpoint", "c:a", 1, 0, 0)'
        p = QueryProvider("5")
        p.query_function = lambda name, *a: p.events.append((name, *a)) or "5"
        mesh = generated_class("mesh")(p)
        self.assertEqual(mesh.add_automesh_fixpoint_from_id(*args), 5)
        self.assertEqual(p.events, [
            ("history", "Mesh.AddAutomeshFixpointFromId:0",
             f'StoreGlobalDataValue("py4cst_result", CStr({command}))'),
            ("RestoreGlobalDataValue", "py4cst_result")])
        p.events.clear()
        self.assertIsNone(mesh.add_automesh_fixpoint_from_id(*args, cache=True, flush_cache="Batch"))
        self.assertEqual(p.events, [("history", "Batch:0", command + os.linesep)])
        mesh.set_save_history(False)
        p.events.clear()
        self.assertEqual(mesh.add_automesh_fixpoint_from_id(*args), 5)
        self.assertEqual([e[0] for e in p.events], ["query"])

    def test_delete_port_flag_follows_the_queued_reset(self):
        p = Provider()
        element = generated_class("lumped_face_element")(p)
        element.reset()
        element.set_port_name("1")
        element.set_delete_port(False)
        self.assertEqual(p.events, [])
        element.create()
        self.assertEqual(len(p.events), 1)
        code = p.events[0][2]
        self.assertLess(code.index("LumpedFaceElement.Reset()"), code.index("DeletePort(False)"))
        self.assertLess(code.index("DeletePort(False)"), code.index("LumpedFaceElement.Create()"))

    def test_changes_of_existing_signals_and_ports_are_sent_at_once(self):
        for wrapper, method, args, code in (
                ("time_signal", "set_excitation_signal_as_reference", ("s", "High Frequency"),
                 'TimeSignal.ExcitationSignalAsReference("s", "High Frequency")'),
                ("time_signal", "resample_excitation_signal", ("s", 0, 2, 0.1, "High Frequency"),
                 'TimeSignal.ExcitationSignalResample("s", 0, 2, 0.1, "High Frequency")'),
                ("material", "convert_material_field", ("in.txt", "out"),
                 'Material.ConvertMaterialField("in.txt", "out")'),
                ("port", "change_text_size", (1, 20), "Port.ChangeTextSize(1, 20)")):
            with self.subTest(method=method):
                p = Provider()
                getattr(generated_class(wrapper)(p), method)(*args)
                self.assertEqual([(e[0], e[2]) for e in p.events], [("history", code + os.linesep)])
                self.assertEqual(p.history.history, [])

    def test_settings_of_existing_wires_are_recorded_at_once(self):
        for method, args in (
                ("set_mesh_extendwidth", ("w", (1, 2, 3))), ("set_mesh_refinement", ("w", True, 2)),
                ("activate_mesh_refinement", ("w", 2)), ("deactivate_mesh_refinement", ("w",)),
                ("set_mesh_volume_refinement", ("w", True, 2)),
                ("activate_mesh_volume_refinement", ("w", 2)),
                ("deactivate_mesh_volume_refinement", ("w",)), ("set_use_for_simulation", ("w",))):
            with self.subTest(method=method):
                p = Provider()
                getattr(generated_class("wire")(p), method)(*args)
                self.assertEqual([event[0] for event in p.events], ["history"])
                self.assertEqual(p.history.history, [])

    def test_floquet_port_names_use_the_spelling_cst_accepts(self):
        for wrapper, enum in (("floquet_port", "Position"), ("fd_solver", "ExcitationPort")):
            values = getattr(generated_class(wrapper), enum)
            self.assertEqual([values.Z_MIN.value, values.Z_MAX.value], ["Zmin", "Zmax"])

    def test_picks_are_sent_with_their_coordinates(self):
        for wrapper in ("discrete_port", "discrete_face_port", "lumped_element",
                        "lumped_face_element"):
            for point in (1, 2):
                method = f"set_pick_as_point{point}"
                with self.subTest(wrapper=wrapper, method=method):
                    with warnings.catch_warnings():
                        warnings.simplefilter("error")
                        name, args = self.cached_args(wrapper, method, (1.5, "-gap/2", 0))
                    self.assertEqual((name, args), (f"SetP{point}", [True, 1.5, "-gap/2", 0]))
                    with self.assertWarnsRegex(UserWarning, "coordinates") as caught:
                        name, args = self.cached_args(wrapper, method)
                    self.assertEqual(caught.filename, __file__)
                    self.assertEqual((name, args), (f"SetP{point}", [True, 0, 0, 0]))

    def test_individual_color_names_the_solid(self):
        p = Provider()
        Solid(p).set_use_individual_color("c:s", False)
        self.assertEqual(p.events, [("history", "Solid: SetUseIndividualColor:0",
                                     'Solid.SetUseIndividualColor("c:s", False)' + os.linesep)])

    def test_queries_send_all_arguments_cst_requires(self):
        for wrapper, method, args, native, sent in (
                ("boundary", "get_unit_cells_distance_dir1", (), "GetUnitCellDs1", ()),
                ("boundary", "get_unit_cells_distance_dir2", (), "GetUnitCellDs2", ()),
                ("boundary", "get_unit_cells_angle_deg", (), "GetUnitCellAngle", ()),
                ("curve", "get_number_of_points", ("i",), "GetNumberOfPoints", ("i",)),
                ("mesh", "get_parallel_mesher_mode", ("Hex",), "GetParallelMesherMode", ("Hex",)),
                ("mesh", "get_max_parallel_mesher_threads", ("Tet",), "GetMaxParallelMesherThreads", ("Tet",)),
                ("material", "get_name_of_material_from_index", (0,), "GetNameOfMaterialFromIndex", (0,))):
            with self.subTest(wrapper=wrapper, method=method):
                p = Provider()
                getattr(generated_class(wrapper)(p), method)(*args)
                self.assertEqual([(e[0], *e[2:]) for e in p.events], [("query", native, sent)])

    def test_port_properties_accept_cst_type_names_and_missing_ports(self):
        for wrapper, extra in (("discrete_port", (0.0, True)), ("discrete_face_port", (True,))):
            cls = generated_class(wrapper)
            for name, expected in (("SParameter", "Sparameter"), ("Voltage", "Voltage"), ("Current", "Current")):
                with self.subTest(wrapper=wrapper, name=name):
                    p = QueryProvider(values=(True, name, 75.0, 1.0, 1.0, 0.0, *extra))
                    self.assertEqual(cls(p).get_properties(1),
                        (cls.PortType(expected), 75.0, 1.0, 1.0, 0.0, *extra))
            with self.subTest(wrapper=wrapper, name="missing"):
                p = QueryProvider(values=(False, "", 0.0, 0.0, 0.0, 0.0, *([0.0] * (len(extra) - 1)), False))
                self.assertIsNone(cls(p).get_properties(4))

    def test_time_domain_solver_excitations_and_frequencies(self):
        solver = generated_class("hf_solver")
        for method, args, native, sent in (
                ("set_excitation", (solver.ListedExcitation.PORT_MODE, "2"),
                 "SetExcitation", ["portmode", "2", 1, "Default", "Default", "Default", True]),
                ("set_excitation", ("planewave", "1", 1, -40, 0, 5.5, False),
                 "SetExcitation", ["planewave", "1", 1, -40, 0, 5.5, False]),
                ("set_additional_frequencies", ([2.25, 3],), "AdditionalFrequencies", ["2.25;3"]),
                ("set_frequency_sample_rule", (solver.FrequencySampleRule.STEP,),
                 "FrequencySampleRuleLin", ["Step"])):
            with self.subTest(method=method, args=args):
                self.assertEqual(self.cached_args("hf_solver", method, *args), (native, sent))

    def test_line_is_not_taken_for_the_vba_statement(self):
        p = Provider()
        generated_class("line")(p).set_end_point_x(4, cache=True, flush_cache=None)
        self.assertEqual(p.history.history[-1].to_vba_code(), "[Line].X2(4)")

    def test_curve_names_are_split(self):
        for text, names in (("", []), ("curve1", ["curve1"]), ("a:l1,a:l2", ["a:l1", "a:l2"])):
            for method in ("get_all_curve_names", "get_all_curve_item_names"):
                with self.subTest(text=text, method=method):
                    curve = generated_class("curve")(QueryProvider(text))
                    self.assertEqual(getattr(curve, method)(), names)

    def test_step_and_touchstone_exports_stay_out_of_the_history(self):
        cls, p = generated_class("step"), QueryProvider()
        step = cls(p)
        step.reset()
        step.set_file_name("a.stp")
        step.write("c:s")
        # The settings are recorded, the export itself is only executed
        self.assertEqual(p.events, [
            ("history", "Export STEP:0",
             f'STEP.Reset(){os.linesep}STEP.FileName("a.stp"){os.linesep}'),
            ("direct", "STEP", "Write", ("c:s",))])
        cls, p = generated_class("touchstone"), QueryProvider()
        touchstone = cls(p)
        touchstone.reset()
        touchstone.set_format(cls.Format.REAL_IMAGINARY)
        touchstone.set_file_version(cls.FileVersion.TOUCHSTONE_2)
        touchstone.write()
        self.assertEqual(p.events, [
            ("direct", "TOUCHSTONE", "Reset", ()),
            ("direct", "TOUCHSTONE", "Format", ("RI",)),
            ("direct", "TOUCHSTONE", "ExportFileVersion", ("TS_2.0",)),
            ("direct", "TOUCHSTONE", "Write", ())])

    def test_missing_shapes_and_picks_have_no_coordinates(self):
        for wrapper, method, args, size in (
                ("solid", "get_point_coordinates", ("c:s", "1"), 3),
                ("solid", "get_loose_bounding_box_of_shape", ("c:s",), 6),
                ("pick", "get_picked_point_coordinates_by_index", (0,), 3),
                ("curve", "sample_coordinates", ("c:l", 0.5), 3)):
            values = tuple(float(i) for i in range(size))
            with self.subTest(wrapper=wrapper, method=method):
                cls = generated_class(wrapper)
                found = getattr(cls(QueryProvider(values=(True, *values))), method)(*args)
                missing = getattr(cls(QueryProvider(values=(False, *values))), method)(*args)
                self.assertEqual(found, values)
                self.assertIsNone(missing)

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
