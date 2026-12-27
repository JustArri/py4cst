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

    def curve_polygon(self):
        self.project.get_modeler().add_to_history(
            "Create polygon",
            'With Polygon\n.Reset\n.Name "poly"\n.Curve "curve"\n.Point 0, 0\n'
            '.LineTo 10, 0\n.LineTo 10, 10\n.LineTo 0, 10\n.Create\nEnd With')

    def test_wire_mesh_settings_rebuild(self):
        import tempfile
        from py4cst.cst.wrappers import Wire
        wire = Wire(self.project)
        wire.reset()
        wire.set_name("w")
        wire.set_type("BondWire")
        wire.set_height(1)
        wire.set_radius(0.1)
        wire.set_point1((0, 0, 0))
        wire.set_point2((10, 0, 0))
        wire.set_material("PEC")
        wire.create(flush_cache="Create Wire")
        length = wire.get_length("w")
        self.assertGreater(length, 10)
        for call in (
                lambda: wire.set_mesh_extendwidth("w", (1, 2, 3)),
                lambda: wire.set_mesh_refinement("w", True, 2),
                lambda: wire.activate_mesh_refinement("w", 3),
                lambda: wire.deactivate_mesh_refinement("w"),
                lambda: wire.set_mesh_volume_refinement("w", True, 2),
                lambda: wire.activate_mesh_volume_refinement("w", 3),
                lambda: wire.deactivate_mesh_volume_refinement("w"),
                lambda: wire.set_use_for_simulation("w", False)):
            call()
        self.project.get_modeler().full_history_rebuild()
        self.assertAlmostEqual(wire.get_length("w"), length)
        # The settings must not wait in the cache for the next create()
        with tempfile.TemporaryDirectory() as folder:
            self.project.save(os.path.join(folder, "wire.cst"))
            history = Path(folder, "wire", "Model", "3D", "ModelHistory.json").read_text()
            for command in ("SetMeshExtendwidth", "SetMeshRefinement", "SetMeshVolumeRefinement",
                            "SetUseForSimulation"):
                self.assertIn(f"Wire.{command}", history)
            self.project.close()  # Unlocks the folder
            self.setUp()

    def test_curve_points_and_segment_deletion(self):
        from py4cst.cst.wrappers import Curve
        self.curve_polygon()
        curve = Curve(self.project)
        count = curve.get_number_of_points("curve:poly")
        self.assertEqual(count, 4)
        curve.delete_curve_item_segment("curve", "poly", 1)
        self.project.get_modeler().full_history_rebuild()
        remaining = [curve.query_method_int("GetNumberOfPoints", f"curve:{name}")
                     for name in self.curve_items()]
        self.assertTrue(remaining)
        self.assertNotEqual(remaining, [count])

    def curve_items(self):
        return [item.split("\\")[-1] for item in self.project.get_modeler().get_tree_items()
                if item.startswith("Curves\\curve\\")]

    def test_anchor_point_position_and_axes(self):
        from py4cst.cst.wrappers import Anchorpoint
        anchor = Anchorpoint(self.project)
        anchor.define("a", (1, 2, 3), (0, 0, 1), (0, 1, 0))
        self.project.get_modeler().full_history_rebuild()
        self.assertEqual(tuple(anchor.get_origin("a")), (1, 2, 3))
        self.assertEqual(tuple(anchor.get_normal("a")), (0, 0, 1))
        self.assertEqual(tuple(anchor.get_u_vector("a")), (0, 1, 0))

    def test_unit_cell_and_floquet_port_settings(self):
        import math
        from py4cst.cst import Project
        from py4cst.cst.wrappers import Boundary, FDSolver, FloquetPort
        self.brick("cell", 0, 1)
        self.project.get_modeler().add_to_history(
            "Unit cell",
            'With Boundary\n.Xmin "unit cell"\n.Xmax "unit cell"\n.Ymin "unit cell"\n'
            '.Ymax "unit cell"\n.Zmin "expanded open"\n.Zmax "expanded open"\n'
            '.UnitCellFitToBoundingBox False\n.UnitCellDs1 5\n.UnitCellDs2 7\n'
            '.UnitCellAngle 60\nEnd With')
        boundary = Boundary(self.project)
        self.assertAlmostEqual(boundary.get_unit_cells_distance_dir1(), 5)
        self.assertAlmostEqual(boundary.get_unit_cells_distance_dir2(), 7)
        self.assertAlmostEqual(boundary.get_unit_cells_angle_deg(), 60)
        port = FloquetPort(self.project)
        port.reset()
        port.prepare_port(FloquetPort.Position.Z_MIN)
        port.prepare_port(FloquetPort.Position.Z_MAX)
        port.set_dialog_phi_rad(math.pi / 6)
        port.set_polarization_independent_of_phi_rad(math.pi / 6)
        self.project.set_solver_type(Project.SolverType.HF_FREQUENCY_DOMAIN)
        solver = FDSolver(self.project)
        solver.reset_excitation_list()
        for position in FDSolver.ExcitationPort:
            solver.add_item_to_excitation_list(position, FDSolver.ExcitationMode.TE_0_0)
        self.project.get_modeler().full_history_rebuild()
        self.assertTrue(port.is_port_at_z_min() and port.is_port_at_z_max())
        self.assertEqual(self.project.get_solver_type(), Project.SolverType.HF_FREQUENCY_DOMAIN)

    def test_discrete_port_properties_and_deletion(self):
        from py4cst.cst.wrappers import DiscretePort
        port = DiscretePort(self.project)
        port.reset()
        port.set_number(1)
        port.set_type(DiscretePort.PortType.S_PARAMETER)
        port.set_impedance(75)
        port.set_point1((0, 0, 0))
        port.set_point2((0, 0, 1))
        port.create()
        self.assertEqual(self.port_count(), 1)
        self.assertEqual(port.get_properties(1)[:2], (DiscretePort.PortType.S_PARAMETER, 75))
        self.assertIsNone(port.get_properties(4))
        port.delete(1)
        self.assertEqual(self.port_count(), 0)
        self.project.get_modeler().full_history_rebuild()
        self.assertEqual(self.port_count(), 0)

    def port_count(self):
        from py4cst.cst import VBATypeName
        return self.project.query_method_t(
            "Solver", "GetNumberOfPorts", VBATypeName.Long)[0]

    def test_discrete_face_port_properties(self):
        from py4cst.cst.wrappers import DiscreteFacePort, Pick
        self.brick("a", 0, 1)
        self.brick("b", 2, 3)
        pick = Pick(self.project)
        pick.pick_edge_from_point("cell:a", (1, 0.5, 0))
        pick.pick_edge_from_point("cell:b", (2, 0.5, 0))
        port = DiscreteFacePort(self.project)
        port.reset()
        port.set_number(3)
        port.set_type(DiscreteFacePort.PortType.SPARAMETER)
        port.set_impedance(75)
        port.set_pick_as_point1((1, 0.5, 0))
        port.set_pick_as_point2((2, 0.5, 0))
        port.set_monitor(True)
        port.create()
        port_type, impedance, _, _, _, monitor = port.get_properties(3)
        self.assertEqual(port_type, DiscreteFacePort.PortType.SPARAMETER)
        self.assertEqual((impedance, monitor), (75, True))
        self.assertIsNone(port.get_properties(4))

    def test_picked_elements_survive_reopening(self):
        import subprocess
        import tempfile
        from py4cst.cst.wrappers import (
            DiscreteFacePort, DiscretePort, LumpedElement, LumpedFaceElement, Pick)
        self.brick("a", 0, 1)
        self.brick("b", 2, 3)
        pick = Pick(self.project)
        for cls, name in ((DiscreteFacePort, 1), (DiscretePort, 2), (LumpedElement, "R"),
                          (LumpedFaceElement, "RF")):
            on_face = cls in (DiscreteFacePort, LumpedFaceElement)
            z = {DiscreteFacePort: 0, LumpedFaceElement: 1, DiscretePort: 0, LumpedElement: 1}[cls]
            y = 0.5 if on_face else 0
            pick.clear_all_picks()
            for solid, x in (("cell:a", 1), ("cell:b", 2)):
                if on_face:
                    pick.pick_edge_from_point(solid, (x, y, z))
                else:
                    pick.pick_point_from_coordinates((x, y, z))
            element = cls(self.project)
            element.reset()
            if isinstance(name, int):
                element.set_number(name)
                element.set_type("Sparameter")
                element.set_impedance(50)
            else:
                element.set_name(name)
                element.set_type(cls.Type.RLC_SERIAL)
                element.set_resistance(50)
            element.set_pick_as_point1((1, y, z))
            element.set_pick_as_point2((2, y, z))
            element.create()
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "picks.cst")
            self.project.save(path)
            self.project.close()
            self.setUp()
            # CST shows the error in a dialog, which blocks until the time limit. Quiet mode
            # would hide it, so another CST opens the project in the normal mode.
            code = ("import sys; sys.path.insert(0, sys.argv[1])\n"
                    "from py4cst.cst import Interface\n"
                    "i = Interface(start_mode=Interface.StartMode.New)\n"
                    "i.set_quiet_mode(False)\n"
                    "i.open_project(sys.argv[2]).close()\n"
                    "i.close()\nprint('opened')")
            source = str(Path(__file__).resolve().parents[1] / "src")
            result = subprocess.run([sys.executable, "-c", code, source, path], timeout=120,
                                    capture_output=True, text=True)
            self.assertIn("opened", result.stdout, result.stderr)

    def test_solid_changes_survive_rebuild(self):
        from py4cst.cst.wrappers import Brick, Component, Cylinder, Pick, WCS
        solid, pick, wcs, brick = self.solid, Pick(self.project), WCS(self.project), Brick(self.project)
        cylinder = Cylinder(self.project)
        half = 0.1 * 0.5 ** 0.5
        steps = (
            ("blend", "edge", (1, 0.5, 1), lambda s, x: solid.blend_edge(0.1)),
            ("chamfer1", "edge", (1, 0.5, 1), lambda s, x: solid.chamfer_edge1_deg(
                0.1, 30, pick.get_face_id_from_point(s, (x + 0.5, 0.5, 1)))),
            ("chamfer2", "edge", (1, 0.5, 1), lambda s, x: solid.chamfer_edge2_deg(
                0.1, 30, pick.get_face_id_from_point(s, (x + 0.5, 0.5, 1)))),
            ("shell", "face", (0.5, 0.5, 1),
             lambda s, x: solid.shell_advanced(s, solid.Key.INSIDE, 0.1, True)),
            ("sheet", None, None, lambda s, x: solid.thicken_sheet_advanced(
                s, solid.Key.OUTSIDE, 0.1, True)),
            ("move", "face", (0.5, 0.5, 1), lambda s, x: solid.move_selected_face((0, 0, 0.3))),
            ("planar", "face", (0.5, 0.5, 1), lambda s, x: solid.move_selected_planar_face(0.2)),
            ("offset", "face", (0.5, 0.5, 1), lambda s, x: solid.offset_selected_faces(0.4)),
            ("remove", "face", (0.9 + half, 0.5, 0.9 + half),
             lambda s, x: solid.remove_selected_faces()),
            ("cylinder", "face", (1, 0.5, 0.5), lambda s, x: solid.set_selected_face_radius(0.4)),
            ("slice", None, None, lambda s, x: solid.slice_shape("slice", "cell")),
        )
        changed = set()
        for i, (name, kind, point, change) in enumerate(steps):
            x, shape = 3 * i, f"cell:{name}"
            if name == "cylinder":
                cylinder.reset()
                cylinder.set_name(name)
                cylinder.set_component("cell")
                cylinder.set_material("PEC")
                cylinder.set_axis("z")
                cylinder.set_outer_radius(0.5)
                cylinder.set_inner_radius(0)
                cylinder.set_x_center(x + 0.5)
                cylinder.set_y_center(0.5)
                cylinder.set_z_range(0, 1)
                cylinder.set_num_segments(0)
                cylinder.create()
            else:
                brick.reset()
                brick.set_name(name)
                brick.set_component("cell")
                brick.set_material("PEC")
                brick.set_x_range(x, x + 1)
                brick.set_y_range(0, 1)
                brick.set_z_range(0, 0 if name == "sheet" else 1)
                brick.create()
            pick.clear_all_picks()
            if name == "remove":
                pick.pick_edge_from_point(shape, (x + 1, 0.5, 1))
                solid.blend_edge(0.1)
                pick.clear_all_picks()
            if name == "slice":
                wcs.set_mode(WCS.Mode.LOCAL)
                wcs.set_origin((0, 0, 0.3))
            if kind:
                getattr(pick, f"pick_{kind}_from_point")(shape, (x + point[0], *point[1:]))
            before = self.volume(shape)
            with self.subTest(change=name):
                change(shape, x)
                self.assertNotAlmostEqual(self.volume(shape), before, places=4)
                changed.add(name)
        self.assertEqual(len(changed), len(steps))
        solid.attach_active_wcs("cell:blend")
        wcs.set_mode(WCS.Mode.GLOBAL)
        solid.change_individual_color("cell:move", (10, 20, 30))
        solid.set_use_individual_color("cell:move")
        solid.set_mesh_step_width("cell:move", (0.1, 0.1, 0.1))
        solid.set_mesh_extend_width("cell:move", (0.1, 0.1, 0.1))
        solid.set_automesh_fixpoints("cell:move", False)
        solid.set_material_based_refinement("cell:move")
        solid.set_mesh_properties("cell:move", solid.MeshApproximation.STAIRCASE)
        solid.set_use_for_simulation("cell:move", False)
        solid.set_use_thin_sheet_mesh_for_shape("cell:move", False)
        solid.set_mesh_refinement("cell:move", True, 2, True, 3)
        Component(self.project).create("fill")
        solid.fillup_space_advanced("space", "fill", "Vacuum")
        volumes = {name: self.volume(name) for name in self.names()}
        self.assertIn("fill:space", volumes)
        self.assertEqual(len(volumes), len(steps) + 2)  # The sliced part and the filled space
        self.project.get_modeler().full_history_rebuild()
        self.assertEqual(self.names(), set(volumes))
        for name, volume in volumes.items():
            with self.subTest(name=name):
                self.assertAlmostEqual(self.volume(name), volume, places=6)

    def test_waveguide_port_mode_line(self):
        from py4cst.cst.wrappers import Port
        self.brick("a", 0, 1)
        port = Port(self.project)
        port.reset()
        port.set_number(1)
        port.set_orientation("zmin")
        port.set_coordinates("Free")
        port.set_x_range(0, 1)
        port.set_y_range(0, 1)
        port.set_z_range(0, 0)
        port.add_mode_line_by_point(1, (0, 0.5, 0), (1, 0.5, 0))
        port.create()
        self.assertEqual(self.port_count(), 1)
        self.project.get_modeler().full_history_rebuild()
        self.assertEqual(self.port_count(), 1)

    def test_port_text_size_and_reference_signal_reach_cst(self):
        from py4cst.cst.wrappers import Port, TimeSignal
        self.brick("a", 0, 1)
        port = Port(self.project)
        port.reset()
        port.set_number(1)
        port.set_orientation("zmin")
        port.set_coordinates("Free")
        port.set_x_range(0, 1)
        port.set_y_range(0, 1)
        port.set_z_range(0, 0)
        port.create()
        port.change_text_size(1, 20)
        signal = TimeSignal(self.project)
        signal.set_excitation_signal_as_reference("default", "High Frequency")
        self.assertEqual(self.project.get_history_list_generator().history, [])
        with self.assertRaises(Exception):  # CST has really read the command
            signal.set_excitation_signal_as_reference("missing", "High Frequency")
        self.project.get_modeler().full_history_rebuild()
        self.assertEqual(self.port_count(), 1)

    def test_fixpoint_ids_and_curve_count_are_returned(self):
        from py4cst.cst.wrappers import Curve, Mesh
        self.brick("a", 0, 1)
        mesh = Mesh(self.project)

        def add(corner):
            return mesh.add_automesh_fixpoint_from_id(
                (True, True, True), "Endpoint", "cell:a", corner, 0, 0)
        self.assertEqual([add(1), add(2)], [1, 2])
        self.project.get_modeler().full_history_rebuild()
        self.assertEqual(add(3), 3)  # The first two are still there
        curve = Curve(self.project)
        curve.new_curve("one")
        curve.new_curve("two")
        self.assertEqual(curve.start_curve_name_iteration("all"), 2)

    def test_material_values_are_returned(self):
        from py4cst.cst.wrappers import Material
        material = Material(self.project)
        add = self.project.get_modeler().add_to_history
        add("define m", 'With Material\n.Reset\n.Name "m"\n.FrqType "all"\n.Type "Normal"\n'
            '.SetMaterialUnit "GHz", "mm"\n.Epsilon 2.5\n.Mu 3.5\n.Sigma 4\n.SigmaM 5\n.Rho 7\n'
            '.ThermalConductivity 8\n.Colour 0.25, 0.5, 0.75\n.Create\nEnd With')
        for name, value in (("epsilon", 2.5), ("mu", 3.5), ("el_sigma", 4), ("mag_sigma", 5),
                            ("thermal_conductivity", 8)):
            with self.subTest(name=name):
                self.assertEqual(getattr(material, f"get_{name}")("m"), (value,) * 3)
        self.assertEqual(material.get_color_rgb("m"), (0.25, 0.5, 0.75))
        self.assertEqual(material.get_rho("m"), 7)
        for name in ("dynamic_viscosity", "emissivity", "specific_heat", "heat_capacity",
                     "blood_flow", "metabolic_rate", "voxel_convection"):
            with self.subTest(name=name):
                self.assertIsInstance(getattr(material, f"get_{name}")("m"), float)
        with self.assertRaises(Exception):
            material.get_epsilon("missing")
        add("define metal", 'With Material\n.Reset\n.Name "metal"\n.Type "Lossy metal"\n'
            '.Sigma 1e6\n.Create\nEnd With')
        self.assertIs(material.get_type_of_material("metal"), Material.Type.LOSSY_METAL)
        self.assertIs(material.get_type_of_material("m"), Material.Type.NORMAL)
        add("background", 'Background.Type "Lossy metal"')
        self.assertIs(material.get_type_of_background_material(), Material.Type.LOSSY_METAL)

    def test_monitor_types_and_domains_are_returned(self):
        from py4cst.cst.wrappers import Monitor, Solver
        Solver(self.project).set_frequency_range(1, 10)
        monitor, types = Monitor(self.project), Monitor.FieldType
        expected = {}
        for field_type in (types.E_FIELD, types.H_FIELD, types.POWER_FLOW, types.CURRENT,
                           types.POWER_LOSS, types.E_ENERGY, types.H_ENERGY, types.FARFIELD):
            for domain in ("Frequency", "Time"):
                if field_type is types.FARFIELD and domain == "Time":
                    continue
                name = f"{field_type.name} {domain}"
                self.project.get_modeler().add_to_history(
                    f"define {name}", f'With Monitor\n.Reset\n.Name "{name}"\n'
                    f'.Domain "{domain}"\n.FieldType "{field_type.value}"\n.Frequency 5\n'
                    '.Tstart 0\n.Tstep 1\n.Tend 2\n.UseTend True\n.Create\nEnd With')
                expected[name] = (field_type, Monitor.Domain(domain.lower()))
        self.assertEqual({
            monitor.get_monitor_name_from_index(k): (monitor.get_monitor_type_from_index(k),
                                                     monitor.get_monitor_domain_from_index(k))
            for k in range(monitor.get_number_of_monitors())}, expected)

    def test_boundary_and_mesh_answers(self):
        from py4cst.cst.wrappers import Boundary, FDSolver, FloquetPort, LumpedElement, Mesh
        boundary, mesh = Boundary(self.project), Mesh(self.project)
        for symmetry in (Boundary.ThermalSymmetryType.ISOTHERMAL,
                         Boundary.ThermalSymmetryType.ADIABATIC, Boundary.ThermalSymmetryType.NONE):
            for axis in "xyz":
                with self.subTest(axis=axis, symmetry=symmetry):
                    getattr(boundary, f"set_thermal_symmetry_{axis}")(symmetry)
                    self.assertIs(getattr(boundary, f"get_thermal_symmetry_{axis}")(), symmetry)
        add = self.project.get_modeler().add_to_history
        for flag in (True, False):
            add(f"gap detection {flag}", f"Mesh.FastPBAGapDetection {flag}")
            self.assertIs(mesh.is_fpba_gap_detection_active(), flag)
        self.assertIs(mesh.is_fpba_used(), True)
        self.assertEqual(len(FDSolver(self.project).get_rcs_sweep_properties()), 9)

        self.assertIsNone(boundary.get_unit_cell_scan_angle()[2])  # No unit cell yet
        for side in ("x_min", "x_max", "y_min", "y_max"):
            getattr(boundary, f"set_type_{side}")("unit cell")
        for direction in Boundary.Direction:
            add(f"scan {direction.value}", "Boundary.SetPeriodicBoundaryAnglesDirection "
                f'"{direction.value}"\nBoundary.SetPeriodicBoundaryAngles 30, 40')
            self.assertEqual(boundary.get_unit_cell_scan_angle(), (30, 40, direction))
        for side in ("z_min", "z_max"):
            getattr(boundary, f"set_type_{side}")("expanded open")
        add("floquet", 'With FloquetPort\n.Reset\n.SetCustomizedListFlag True\n.Port "Zmax"\n'
            '.SetNumberOfModesConsidered 2\n.AddMode "TE", 0, 0\n.AddMode "TM", 1, -1\nEnd With')
        floquet, modes = FloquetPort(self.project), []
        floquet.invoke_method("Port", "Zmax")
        more = floquet.reset_mode_iterator()
        while more:
            modes.append(floquet.get_mode())
            more = floquet.advance_mode_iterator()
        self.assertEqual(modes, [("TE", 0, 0), ("TM", 1, -1)])

        for k in (1, 2):
            add(f"element {k}", f'With LumpedElement\n.Reset\n.SetName "e{k}"\n'
                f'.SetType "RLCSerial"\n.SetR 50\n.SetP1 False, 0, 0, {k}\n'
                f'.SetP2 False, 1, 0, {k}\n.Create\nEnd With')
        self.assertEqual(LumpedElement(self.project).start_name_iteration(), 2)

    def test_direct_calls_and_vba_give_the_same_values(self):
        from unittest import mock
        from py4cst.cst import Modeler, VBATypeName as V
        from py4cst.cst.ivba_runtime import DirectCallNotSupported
        from py4cst.cst.wrappers import Solver
        self.brick("a", 0, 2)
        project = self.project
        queries = (
            lambda: project.query_function("GetSolverType"),
            lambda: project.query_method("Solid", "GetNameOfShapeFromIndex", 0),
            lambda: project.query_method("Solid", "GetNumberOfShapes"),
            lambda: float(project.query_method("Solid", "GetVolume", "cell:a")),
            lambda: project.query_method("Solid", "DoesExist", "cell:missing"),
            lambda: project.query_method_t(
                "Material", "GetEpsilon", None, "Vacuum", V.Double, V.Double, V.Double),
            lambda: project.query_method_t(
                "WCS", "GetOrigin", V.Boolean, "missing", V.Double, V.Double, V.Double),
            lambda: project.query_method_t(
                "DiscretePort", "GetProperties", V.Boolean, 1, V.String, V.Double, V.Double,
                V.Double, V.Double, V.Double, V.Boolean))
        messages = len(project.get_messages())
        results = [query() for query in queries]
        # CST 2027 refuses this one as a direct call
        self.assertIs(Solver(project).are_ports_subsequently_named(), True)
        with mock.patch.object(Modeler, "call_directly", side_effect=DirectCallNotSupported):
            self.assertEqual([query() for query in queries], results)
            text = " a \r\n; b " + "x" * 50000
            self.assertEqual(project.query_vba('" a " & vbCrLf & "; b " & String(50000, "x")'), text)
            self.assertEqual(len(project.get_messages()), messages)  # The log stays clean
            with self.assertRaises(RuntimeError):
                project.query_method("Material", "GetTypeOfMaterial", "missing")
        self.assertEqual(results[1:5], ["cell:a", "1", results[3], "False"])
        with self.assertRaises(RuntimeError):
            project.query_method("Material", "GetTypeOfMaterial", "missing")

    def assertCoordinates(self, actual, expected, msg=None):
        self.assertIsNotNone(actual, msg)
        self.assertEqual(len(actual), len(expected), msg)
        for value, wanted in zip(actual, expected):
            self.assertAlmostEqual(value, wanted, 4, f"{msg}: {actual} != {expected}")

    def curve_shape(self, cls, name, *settings):
        shape = cls(self.project)
        shape.reset()
        shape.set_name(name)
        shape.set_curve("curves")
        for method, *args in settings:
            getattr(shape, method)(*args)
        shape.create()

    def test_solid_queries(self):
        from py4cst.cst.wrappers import Material
        solid, project = self.solid, self.project
        material = Material(project)
        material.reset()
        material.set_name("heavy")
        material.set_material_density(2000)
        material.create()
        self.assertEqual(solid.get_number_of_shapes(), 0)
        self.brick("a", 0, 2, "heavy")
        self.brick("b", 5, 6)
        a = "cell:a"
        self.assertTrue(solid.does_exist(a))
        self.assertFalse(solid.does_exist("cell:c"))
        self.assertFalse(solid.does_exist(f"cell:{solid.get_next_free_name()}"))
        self.assertEqual(solid.get_number_of_shapes(), 2)
        self.assertEqual(
            {solid.get_name_of_shape_from_index(0), solid.get_name_of_shape_from_index(1)},
            {a, "cell:b"})
        self.assertEqual(solid.get_name_of_shape_from_index(2), "")
        self.assertEqual(solid.get_material_name_for_shape(a), "heavy")
        self.assertAlmostEqual(solid.get_volume(a), 2)
        self.assertAlmostEqual(solid.get_area(a), 10)
        self.assertAlmostEqual(solid.get_mass(a) / solid.get_volume(a) / 2000 * 1e9, 1, 5)
        x_min, x_max, y_min, y_max, z_min, z_max = solid.get_loose_bounding_box_of_shape(a)
        for low, high, end in ((x_min, x_max, 2), (y_min, y_max, 1), (z_min, z_max, 1)):
            self.assertLessEqual(low, 1e-6)
            self.assertGreaterEqual(high, end - 1e-6)
            self.assertLess(high - low, end + 1)
        self.assertIsNone(solid.get_loose_bounding_box_of_shape("cell:c"))
        self.assertEqual(solid.get_number_of_points(a), 8)
        corners = {tuple(round(value, 6) + 0.0 for value in solid.get_point_coordinates(a, str(pid)))
                   for pid in range(1, 9)}
        self.assertEqual(corners, {(x, y, z) for x in (0, 2) for y in (0, 1) for z in (0, 1)})
        self.assertGreater(solid.get_any_face_id_from_solid(a), 0)
        self.assertTrue(solid.is_solid_shape(a))
        self.assertFalse(solid.is_hybrid_shape(a))
        self.assertTrue(solid.is_point_inside_shape((1, 0.5, 0.5), a))
        self.assertFalse(solid.is_point_inside_shape((3, 0.5, 0.5), a))
        self.assertTrue(solid.is_point_on_any_edge_of_shape((1, 0, 0), a))
        self.assertFalse(solid.is_point_on_any_edge_of_shape((1, 0.5, 0), a))
        if "2024" in self.interface.get_version():
            return
        self.assertTrue(solid.is_considered_for_simulation(a))
        solid.set_use_for_simulation(a, False)
        self.assertFalse(solid.is_considered_for_simulation(a))
        self.assertTrue(solid.is_considered_for_bounding_box(a))
        self.assertFalse(solid.is_individual_color_enabled(a))
        solid.set_use_individual_color(a, True)
        solid.change_individual_color(a, (255, 0, 51))
        self.assertTrue(solid.is_individual_color_enabled(a))
        self.assertCoordinates(solid.get_color(a), (1, 0, 0.2))
        self.assertFalse(solid.check_intersection_for("cell:b"))
        self.brick("c", 5.5, 7, "heavy")
        self.assertFalse(solid.check_intersection_for("cell:b"))  # The metal keeps its shape
        self.assertTrue(solid.check_intersection_for("cell:c"))
        self.assertEqual(solid.get_next_encountered_intersection(), "cell:b")
        self.assertEqual(solid.get_next_encountered_intersection(), "")

    def test_curve_shapes(self):
        from math import asinh, pi, sqrt
        from py4cst.cst.wrappers import (
            Circle, Curve, Ellipse, Line, Polygon, Polygon3D, Rectangle, Spline)
        curve = Curve(self.project)
        curve.new_curve("curves")
        self.curve_shape(Line, "line", ("set_start_point_x", 1), ("set_start_point_y", 2),
                         ("set_end_point_x", 4), ("set_end_point_y", 6))
        self.curve_shape(Circle, "circle", ("set_radius", 2), ("set_center_x", 1),
                         ("set_center_y", 3), ("set_infinite_number_of_segments",))
        self.curve_shape(Circle, "hexagon", ("set_radius", 2), ("set_center_x", 1),
                         ("set_center_y", 3), ("set_number_of_segments", 6))
        self.curve_shape(Ellipse, "ellipse", ("set_x_radius", 3), ("set_y_radius", 1),
                         ("set_center_x", 1), ("set_center_y", 3), ("set_number_of_segments", 0))
        self.curve_shape(Rectangle, "rectangle", ("set_x_range", 1, 3), ("set_y_range", -1, 4))
        self.curve_shape(Polygon, "polygon", ("set_first_point", (0, 0)), ("add_line_to", (3, 0)),
                         ("add_line_relative", (0, 4)), ("add_line_to", (0, 0)))
        self.curve_shape(Polygon3D, "polygon3d", ("add_point", (0, 0, 0)), ("add_point", (1, 2, 2)),
                         ("add_point", (1, 2, 7)))
        self.curve_shape(Spline, "spline", ("set_first_point", (0, 0)), ("add_point", (1, 1)),
                         ("add_point_relative", (1, -1)))
        h = (3 - 1) ** 2 / (3 + 1) ** 2
        ellipse = pi * 4 * (1 + 3 * h / (10 + sqrt(4 - 3 * h)))
        closed = {"circle", "hexagon", "ellipse", "rectangle", "polygon"}
        lengths = {"line": 5, "circle": 4 * pi, "hexagon": 12, "ellipse": ellipse, "rectangle": 14,
                   "polygon": 12, "polygon3d": 8,
                   "spline": sqrt(2) + asinh(1)}  # The parabola attracted by the middle point
        for rebuilt in (False, True):
            if rebuilt:
                self.project.get_modeler().full_history_rebuild()
            for name, length in lengths.items():
                with self.subTest(name=name, rebuilt=rebuilt):
                    item = f"curves:{name}"
                    self.assertAlmostEqual(curve.get_length(item) / length, 1, 3)
                    self.assertEqual(curve.is_closed(item), name in closed)
        if "2024" in self.interface.get_version():
            return
        self.assertTrue(curve.is_curve("curves"))
        self.assertFalse(curve.is_curve("nothing"))
        curve.new_curve("empty")
        self.assertEqual(set(curve.get_all_curve_names()), {"curves", "empty"})
        items = curve.get_all_curve_item_names("curves")
        self.assertEqual({item.split(":")[-1] for item in items}, set(lengths))
        self.assertEqual(curve.get_all_curve_item_names("empty"), [])
        for position, point in ((0, (1, 2, 0)), (0.5, (2.5, 4, 0)), (1, (4, 6, 0))):
            self.assertCoordinates(curve.sample_coordinates("curves:line", position), point)

    def test_curve_corners_and_intersections(self):
        from math import pi, sqrt
        from py4cst.cst.wrappers import (
            BlendCurve, ChamferCurve, Curve, ExtrudeCurve, Line, Rectangle, TrimCurves)
        curve, volumes = Curve(self.project), {}

        def rectangle(folder, name, x, y):
            shape = Rectangle(self.project)
            shape.reset()
            shape.set_name(name)
            shape.set_curve(folder)
            shape.set_x_range(*x)
            shape.set_y_range(*y)
            shape.create()

        def extrude(folder, area):
            shape = ExtrudeCurve(self.project)
            shape.reset()
            shape.set_name(folder)
            shape.set_component("shapes")
            shape.set_material("PEC")
            shape.set_curve(f"{folder}:outline")
            shape.set_thickness(2)
            shape.create()
            volumes[folder] = 2 * area

        for cls, setter, folder, length, area in (
                (BlendCurve, "set_radius", "blended", pi, 48 - (4 - pi)),
                (ChamferCurve, "set_width", "chamfered", 2 * sqrt(2), 48 - 2)):
            curve.new_curve(folder)
            rectangle(folder, "outline", (0, 8), (0, 6))
            corner = cls(self.project)
            corner.reset()
            corner.set_name("corner")
            corner.set_curve(folder)
            corner.set_curve_item1("outline")
            corner.set_curve_item2("outline")
            getattr(corner, setter)(2)
            corner.set_edge_id1(2)
            corner.set_edge_id2(3)
            corner.set_vertex_id1(3)
            corner.set_vertex_id2(3)
            corner.create()
            self.assertAlmostEqual(curve.get_length(f"{folder}:corner"), length, 6)
            self.assertAlmostEqual(curve.get_length(f"{folder}:outline"), 24, 6)
            extrude(folder, area)

        # Corners change the numbers of a rectangle, but not those of separate lines
        curve.new_curve("lines")
        points = ((0, 0), (8, 0), (8, 6), (0, 6), (0, 0))
        for i, (start, end) in enumerate(zip(points, points[1:]), 1):
            line = Line(self.project)
            line.reset()
            line.set_name("outline" if i == 1 else f"line{i}")
            line.set_curve("lines")
            line.set_start_point_x(start[0])
            line.set_start_point_y(start[1])
            line.set_end_point_x(end[0])
            line.set_end_point_y(end[1])
            line.create()
        names = ["outline", "line2", "line3", "line4", "outline"]
        for i, (first, second) in enumerate(zip(names, names[1:]), 1):
            corner = BlendCurve(self.project)
            corner.reset()
            corner.set_name(f"corner{i}")
            corner.set_curve("lines")
            corner.set_curve_item1(first)
            corner.set_curve_item2(second)
            corner.set_radius(1)
            corner.set_edge_id1(1)
            corner.set_edge_id2(1)
            corner.set_vertex_id1(2)
            corner.set_vertex_id2(1)
            corner.create()
        extrude("lines", 48 - (4 - pi))

        # Unite the outlines of two overlapping rectangles
        curve.new_curve("united")
        rectangle("united", "outline", (0, 8), (0, 6))
        rectangle("united", "arm", (5, 12), (2, 4))
        trim = TrimCurves(self.project)
        trim.reset()
        trim.set_curve("united")
        trim.set_curve_item1("outline")
        trim.set_curve_item2("arm")
        trim.set_edges_to_delete1([5])
        trim.set_edges_to_delete2([1, 4, 6])
        trim.trim()
        self.assertAlmostEqual(curve.get_length("united:outline"), 26, 6)
        self.assertAlmostEqual(curve.get_length("united:arm"), 10, 6)
        extrude("united", 48 + 4 * 2)
        for rebuilt in (False, True):
            if rebuilt:
                self.project.get_modeler().full_history_rebuild()
            for name, volume in volumes.items():
                with self.subTest(name=name, rebuilt=rebuilt):
                    self.assertAlmostEqual(self.solid.get_volume(f"shapes:{name}"), volume, 4)

    def test_curves_become_solids(self):
        from math import radians, sqrt, tan
        from py4cst.cst.wrappers import (
            CoverCurve, Curve, ExtrudeCurve, Polygon3D, Rectangle, SweepCurve)
        curve = Curve(self.project)
        curve.new_curve("curves")
        volumes, areas = {}, {}

        def tapered(height, angle_deg):
            slope = tan(radians(angle_deg))
            return 6 * height + 5 * height ** 2 * slope + 4 / 3 * height ** 3 * slope ** 2

        def convert(cls, name, *settings, volume=None, area=None, path=None, keep=False):
            # Touching curves would be used together, so every solid gets its own place
            x = 20 * len(areas)
            self.curve_shape(Rectangle, f"r{name}", ("set_x_range", x, x + 2), ("set_y_range", 0, 3))
            shape = cls(self.project)
            shape.reset()
            shape.set_name(name)
            shape.set_component("shapes")
            shape.set_material("PEC")
            shape.set_curve(f"curves:r{name}")
            items = {f"curves:r{name}": 10}
            if path is not None:
                self.curve_shape(Polygon3D, f"p{name}", ("add_point", (x, 0, 0)),
                                 ("add_point", (x + path[0], *path[1:])))
                shape.set_path(f"curves:p{name}")
                items[f"curves:p{name}"] = sqrt(sum(value ** 2 for value in path))
            for method, *args in settings:
                getattr(shape, method)(*args)
            shape.create()
            volumes[name], areas[name] = volume, area
            for item, length in items.items():
                if keep:
                    self.assertAlmostEqual(curve.get_length(item), length, 6, item)
                    curve.delete_curve_item(*item.split(":"))
                else:
                    with self.assertRaises(RuntimeError, msg=item):
                        curve.get_length(item)

        convert(ExtrudeCurve, "plain", ("set_thickness", 4), volume=24, area=52)
        convert(ExtrudeCurve, "down", ("set_thickness", -4), volume=24, area=52)
        convert(ExtrudeCurve, "narrow", ("set_thickness", 4), ("set_taper_angle_deg", -5),
                volume=tapered(4, -5))
        convert(ExtrudeCurve, "wide", ("set_thickness", 4), ("set_taper_angle_deg", 5),
                volume=tapered(4, 5))
        convert(ExtrudeCurve, "twisted", ("set_thickness", 4), ("set_twist_angle_deg", 30), volume=24)
        convert(ExtrudeCurve, "extruded_copy", ("set_thickness", 4), ("set_delete_profile", False),
                volume=24, area=52, keep=True)
        convert(CoverCurve, "sheet", volume=0, area=6 * 2)  # CST counts both sides
        convert(CoverCurve, "sheet_copy", ("set_delete_curve", False), volume=0, area=12, keep=True)
        up, tilted = (0, 0, 5), (0, 5, 5)
        convert(SweepCurve, "swept", path=up, volume=30, area=62)
        convert(SweepCurve, "swept_copy", ("set_delete_profile", False), ("set_delete_path", False),
                path=up, volume=30, area=62, keep=True)
        convert(SweepCurve, "swept_narrow", ("set_taper_angle_deg", -5), path=up,
                volume=tapered(5, -5))
        convert(SweepCurve, "swept_twisted", ("set_twist_angle_deg", 30), path=up, volume=30)
        convert(SweepCurve, "swept_perpendicular", ("set_project_profile_to_path", True), path=tilted,
                volume=30 * sqrt(2))
        convert(SweepCurve, "swept_cut", path=tilted, volume=25.5)
        convert(SweepCurve, "swept_full_length", ("set_cut_end_off", False), path=tilted, volume=30)
        for rebuilt in (False, True):
            if rebuilt:
                self.project.get_modeler().full_history_rebuild()
            for name, volume in volumes.items():
                with self.subTest(name=name, rebuilt=rebuilt):
                    solid = f"shapes:{name}"
                    self.assertAlmostEqual(self.solid.get_volume(solid), volume, 4)
                    self.assertEqual(self.solid.is_solid_shape(solid), volume > 0)
                    if areas[name] is not None:
                        self.assertAlmostEqual(self.solid.get_area(solid), areas[name], 4)
            z_min, z_max = self.solid.get_loose_bounding_box_of_shape("shapes:down")[4:]
            self.assertLess(z_min, -3.99)
            self.assertLess(z_max, 1)

    def test_helices(self):
        from math import hypot, pi
        from py4cst.cst.wrappers import (
            AnalyticalCurve, Circle, Curve, HelicalCurve, SweepCurve)
        is_2024 = "2024" in self.interface.get_version()
        curve = Curve(self.project)
        for name in ("curves", "profile"):
            curve.new_curve(name)
        length = hypot(8, 2 * pi * 2 * 2.5)
        # Works in every version
        self.curve_shape(
            AnalyticalCurve, "law", ("set_law_x", "2*cos(t)"), ("set_law_y", "2*sin(t)"),
            ("set_law_z", "8*t/(5*pi)"), ("set_parameter_range", 0, 5 * pi))
        self.assertAlmostEqual(curve.get_length("curves:law"), length, 2)
        path = "curves:law"
        if not is_2024:
            axes = HelicalCurve.Axis
            for name, axis, height, turns, left, start, end in (
                    ("x", axes.X, 8, 0.25, False, (1, 4, 3), (9, 2, 5)),
                    ("y", axes.Y, 8, 0.25, False, (1, 2, 5), (3, 10, 3)),
                    ("z", axes.Z, 8, 0.25, False, (3, 2, 3), (1, 4, 11)),
                    ("left", axes.Z, 8, 0.25, True, (3, 2, 3), (1, 0, 11)),
                    ("down", axes.Z, -8, 0.25, False, (3, 2, 3), (1, 4, -5)),
                    ("long", axes.Z, 8, 2.5, False, (3, 2, 3), (-1, 2, 11))):
                settings = [("set_axis", axis), ("set_center_x", 1), ("set_center_y", 2),
                            ("set_center_z", 3), ("set_height", height), ("set_radius", 2),
                            ("set_number_of_turns", turns)]
                if left:
                    settings.append(("set_counterclockwise", False))
                self.curve_shape(HelicalCurve, name, *settings)
                with self.subTest(name=name):
                    item = f"curves:{name}"
                    self.assertCoordinates(curve.get_point_coordinates(item, 1), start)
                    self.assertCoordinates(curve.get_point_coordinates(item, 2), end)
                    self.assertAlmostEqual(
                        curve.get_length(item), hypot(8, 2 * pi * 2 * turns), 6)
                if name != "long":
                    curve.delete_curve_item("curves", name)
            self.curve_shape(
                HelicalCurve, "coil", ("set_axis", axes.Z), ("set_height", 8), ("set_radius", 2),
                ("set_number_of_turns", 2.5))
            curve.delete_curve_item("curves", "law")
            path = "curves:coil"
        circle = Circle(self.project)
        circle.reset()
        circle.set_name("circle")
        circle.set_curve("profile")
        circle.set_radius(0.2)
        circle.set_center_x(2)
        circle.create()
        sweep = SweepCurve(self.project)
        sweep.reset()
        sweep.set_name("coil")
        sweep.set_component("shapes")
        sweep.set_material("PEC")
        sweep.set_curve("profile:circle")
        sweep.set_path(path)
        sweep.set_project_profile_to_path()
        sweep.create()
        for rebuilt in (False, True):
            if rebuilt:
                self.project.get_modeler().full_history_rebuild()
            self.assertAlmostEqual(
                self.solid.get_volume("shapes:coil") / (pi * 0.2 ** 2 * length), 1, 2)

    def test_curves_from_edges(self):
        from py4cst.cst.wrappers import Curve, EdgeCurve, ExtrudeCurve, Pick
        curve, pick = Curve(self.project), Pick(self.project)
        curve.new_curve("curves")
        self.brick("a", 0, 4)
        y_min, y_max, _, z_max = self.solid.get_loose_bounding_box_of_shape("cell:a")[2:]
        depth = y_max - y_min
        middle, top = (y_min + y_max) / 2, z_max
        for name, edges, length in (
                ("one", ((2, y_min, top),), 4),
                ("two", ((2, y_min, top), (4, middle, top)), 4 + depth),
                ("loop", ((2, y_min, top), (4, middle, top), (2, y_max, top), (0, middle, top)),
                 8 + 2 * depth)):
            for point in edges:
                pick.pick_edge_from_point("cell:a", point)
            self.curve_shape(EdgeCurve, name)
            with self.subTest(name=name):
                self.assertAlmostEqual(curve.get_length(f"curves:{name}"), length, 6)
                self.assertEqual(pick.get_number_of_picked_edges(), 0)
            if name != "loop":
                curve.delete_curve_item("curves", name)
        with self.assertRaises(RuntimeError):
            self.curve_shape(EdgeCurve, "nothing_picked")
        volume = self.solid.get_volume("cell:a")
        extrude = ExtrudeCurve(self.project)
        extrude.reset()
        extrude.set_name("b")
        extrude.set_component("shapes")
        extrude.set_material("PEC")
        extrude.set_curve("curves:loop")
        extrude.set_thickness(3)
        extrude.create()
        self.project.get_modeler().full_history_rebuild()
        self.assertAlmostEqual(self.solid.get_volume("cell:a"), volume, 6)
        self.assertAlmostEqual(self.solid.get_volume("shapes:b"), 4 * depth * 3, 6)

    def test_lofts_between_curves(self):
        from math import hypot, pi
        from py4cst.cst.wrappers import WCS, Circle, Curve, LoftCurves, Polygon3D, Rectangle
        curve, wcs = Curve(self.project), WCS(self.project)
        sizes = {}

        def loft(name, shapes, *settings, volume=None, area=None, path=False, keep=False):
            items = []
            wcs.set_mode(WCS.Mode.LOCAL)
            for index, (cls, size) in enumerate(zip(shapes, (2, 1))):
                curve.new_curve(f"{name}{index}")
                wcs.set_origin((0, 0, 4 * index))
                shape = cls(self.project)
                shape.reset()
                shape.set_name("shape")
                shape.set_curve(f"{name}{index}")
                if cls is Circle:
                    shape.set_radius(size)
                else:
                    shape.set_x_range(-size, size)
                    shape.set_y_range(-size, size)
                shape.create()
                items.append(f"{name}{index}:shape")
            wcs.set_origin((0, 0, 0))
            wcs.set_mode(WCS.Mode.GLOBAL)
            solid = LoftCurves(self.project)
            solid.reset()
            solid.set_name(name)
            solid.set_component("shapes")
            solid.set_material("PEC")
            for item in items:
                solid.add_curve(item)
            if path:
                curve.new_curve(f"{name}p")
                line = Polygon3D(self.project)
                line.reset()
                line.set_name("shape")
                line.set_curve(f"{name}p")
                line.add_point((0, 0, 0))
                line.add_point((0, 0, 4))
                line.create()
                items.append(f"{name}p:shape")
                solid.set_path(items[-1])
            for method, *args in settings:
                getattr(solid, method)(*args)
            solid.create()
            sizes[name] = volume, area
            for item in items:
                if keep:
                    self.assertGreater(curve.get_length(item), 0, item)
                else:
                    with self.assertRaises(RuntimeError, msg=item):
                        curve.get_length(item)

        side = pi * 3 * hypot(1, 4)
        round_shapes, square_shapes = (Circle, Circle), (Rectangle, Rectangle)
        loft("cone", round_shapes, ("set_solid",), ("set_minimize_twist",),
             volume=pi * 4 * 7 / 3, area=side + 5 * pi)
        loft("surface", round_shapes, volume=0, area=2 * side)  # CST counts both sides
        loft("cone_copy", round_shapes, ("set_solid",), ("set_delete_curves", False),
             volume=pi * 4 * 7 / 3, area=side + 5 * pi, keep=True)
        loft("pyramid", square_shapes, ("set_solid",), volume=4 * (16 + 4 + 8) / 3)
        loft("guided", round_shapes, ("set_solid",), ("set_minimize_twist",), path=True)
        loft("mixed", (Rectangle, Circle), ("set_solid",), ("set_minimize_twist",))
        for rebuilt in (False, True):
            if rebuilt:
                self.project.get_modeler().full_history_rebuild()
            for name, (volume, area) in sizes.items():
                with self.subTest(name=name, rebuilt=rebuilt):
                    solid = f"shapes:{name}"
                    if volume is None:
                        # The path and the mixed shapes have no simple formula
                        self.assertTrue(28 < self.solid.get_volume(solid) < 38)
                    else:
                        self.assertAlmostEqual(self.solid.get_volume(solid), volume, 3)
                    if area is not None:
                        self.assertAlmostEqual(self.solid.get_area(solid), area, 3)
                    self.assertEqual(self.solid.is_solid_shape(solid), name != "surface")

    def test_shapes_from_faces_and_kept_trace_curve(self):
        from py4cst.cst.wrappers import Curve, Line, Pick, TraceFromCurve, Wire
        solid, pick, curve = self.solid, Pick(self.project), Curve(self.project)
        self.brick("a", 0, 2)
        self.brick("b", 1, 3)
        self.brick("c", 3, 4)
        box = solid.get_loose_bounding_box_of_shape("cell:a")
        face = (box[3] - box[2]) * (box[5] - box[4])
        volume = solid.get_volume("cell:a")
        pick.pick_face_from_point("cell:a", (0, (box[2] + box[3]) / 2, (box[4] + box[5]) / 2))
        solid.create_shape_from_faces("sheet", "cell", "PEC")
        self.assertEqual(pick.get_number_of_picked_faces(), 0)
        curve.new_curve("curves")
        for name, keep in (("removed", False), ("kept", True)):
            self.curve_shape(Line, name, ("set_start_point_x", 10), ("set_end_point_x", 15))
            trace = TraceFromCurve(self.project)
            trace.reset()
            trace.set_name(name)
            trace.set_component("cell")
            trace.set_material("PEC")
            trace.set_curve(f"curves:{name}")
            trace.set_thickness(0.1)
            trace.set_width(1)
            trace.set_start_round(False)
            trace.set_end_round(False)
            if keep:
                trace.set_delete_curve(False)
            trace.create()
            self.assertAlmostEqual(solid.get_volume(f"cell:{name}"), 0.5, 6)
            if keep:
                self.assertAlmostEqual(curve.get_length(f"curves:{name}"), 5, 6)
            else:
                with self.assertRaises(RuntimeError):
                    curve.get_length(f"curves:{name}")
        self.project.get_modeler().full_history_rebuild()
        self.assertAlmostEqual(solid.get_area("cell:sheet"), 2 * face, 6)
        self.assertEqual(solid.get_volume("cell:sheet"), 0)
        self.assertAlmostEqual(solid.get_volume("cell:a"), volume, 6)
        if "2024" in self.interface.get_version():
            return
        self.assertFalse(Wire(self.project).does_exist("missing"))
        self.assertTrue(solid.do_these_geometrically_intersect("cell:a", "cell:b"))
        self.assertFalse(solid.do_these_geometrically_intersect("cell:b", "cell:c"))
        self.assertFalse(solid.do_these_geometrically_intersect("cell:a", "cell:c"))
        solid.merge_solids_with_same_material_name("cell")
        for rebuilt in (False, True):
            if rebuilt:
                self.project.get_modeler().full_history_rebuild()
            self.assertEqual(solid.get_number_of_shapes(), 1)

    def test_step_export_and_import(self):
        import shutil
        import tempfile
        from py4cst.cst.wrappers import STEP, WCS, Units
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)

        def file(name):
            return str(Path(folder, f"{name}.stp"))

        def export(name, *settings, write=("write_all",)):
            step = STEP(self.project)
            step.reset()
            step.set_file_name(file(name))
            for method, *args in settings:
                getattr(step, method)(*args)
            getattr(step, write[0])(*write[1:])
            self.assertGreater(Path(file(name)).stat().st_size, 1000)

        def read(name, *settings, unit="mm", origin=None, rebuild=False):
            """Returns the solids of a new project with their range along x."""
            self.project.close()
            self.setUp()
            Units(self.project).set_geometry_unit(unit)
            if origin is not None:
                wcs = WCS(self.project)
                wcs.set_mode(WCS.Mode.LOCAL)
                wcs.set_origin(origin)
            step = STEP(self.project)
            step.reset()
            step.set_file_name(file(name))
            for method, *args in settings:
                getattr(step, method)(*args)
            step.read()
            if rebuild:
                self.project.get_modeler().full_history_rebuild()
            names = [self.solid.get_name_of_shape_from_index(index)
                     for index in range(self.solid.get_number_of_shapes())]
            return {name: tuple(
                round(value, 4) for value in self.solid.get_loose_bounding_box_of_shape(name)[:2])
                for name in names}

        Units(self.project).set_geometry_unit("cm")
        self.brick("a", 0, 2)
        self.brick("b", 5, 6, "Vacuum")
        names = ("set_export_attributes",)
        export("all", names)
        export("plain")
        export("one", names, write=("write", "cell:b"))
        self.project.select_tree_item("Components\\cell\\a")
        export("selected", names, write=("write_selected_solids",))
        wcs = WCS(self.project)
        wcs.set_mode(WCS.Mode.LOCAL)
        wcs.set_origin((100, 0, 0))
        export("moved", names, ("set_export_from_active_coordinate_system",))

        self.project.get_modeler().full_history_rebuild()
        self.assertEqual(self.solid.get_number_of_shapes(), 2)
        with_names = ("set_import_attributes",)
        scaled = ("set_version",), ("set_scale_to_unit",)
        self.assertEqual(read("all", with_names, *scaled, rebuild=True),
                         {"cell:a": (0, 20), "cell:b": (50, 60)})
        self.assertEqual(self.solid.get_material_name_for_shape("cell:b"), "Vacuum")
        self.assertEqual(read("all", with_names, *scaled, unit="cm"),
                         {"cell:a": (0, 2), "cell:b": (5, 6)})
        # CST ignores the unit without the version
        self.assertEqual(read("all", with_names, ("set_scale_to_unit",)),
                         {"cell:a": (0, 2), "cell:b": (5, 6)})
        self.assertEqual(sorted(read("plain", ("set_healing",)).values()), [(0, 2), (5, 6)])
        self.assertEqual(read("one", with_names), {"cell:b": (5, 6)})
        self.assertEqual(read("selected", with_names), {"cell:a": (0, 2)})
        self.assertEqual(read("moved", with_names), {"cell:a": (-100, -98), "cell:b": (-95, -94)})
        self.assertEqual(
            read("all", with_names, ("set_import_to_active_coordinate_system",),
                 origin=(10, 0, 0), rebuild=True), {"cell:a": (10, 12), "cell:b": (15, 16)})
        step = STEP(self.project)
        step.reset()
        step.set_file_name(file("all"))
        step.set_id(1)
        step.read()
        self.assertEqual(self.solid.get_number_of_shapes(), 4)
        if "2024" not in self.interface.get_version():
            self.assertEqual(step.get_id(file("all")), 2)
            self.assertEqual(step.get_id(file("one")), 1)

    def test_monitor_subvolume(self):
        import shutil
        import tempfile
        from py4cst.cst.wrappers import Boundary, DiscretePort, FarfieldPlot, Monitor, Solver, Units
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        Units(self.project).set_geometry_unit("mm")
        Units(self.project).set_frequency_unit("GHz")
        self.project.set_solver_type("HF Time Domain")
        boundary = Boundary(self.project)
        for side in ("x_min", "x_max", "y_min", "y_max", "z_min", "z_max"):
            getattr(boundary, f"set_type_{side}")(Boundary.BoundaryType.EXPANDED_OPEN)
        solver = Solver(self.project)
        solver.set_frequency_range(1, 10)
        port = DiscretePort(self.project)
        port.reset()
        port.set_number(1)
        port.set_type("SParameter")
        port.set_impedance(50)
        port.set_point1((0, 0, 0))
        port.set_point2((0, 0, 4))
        port.create()
        # Another order of the numbers gives other ranges, or some that end before they start
        low, high = (-2, -3, -4), (5, 6, 7)
        monitor = Monitor(self.project)
        for name, field in (("far", Monitor.FieldType.FARFIELD), ("e", Monitor.FieldType.E_FIELD)):
            monitor.reset()
            monitor.set_name(name)
            monitor.set_domain(Monitor.Domain.FREQUENCY)
            monitor.set_field_type(field)
            monitor.set_frequency(5)
            monitor.set_use_subvolume(True)
            monitor.set_subvolume(low, high)
            monitor.create()
        self.project.save(str(Path(folder, "p.cst")))
        self.assertIs(solver.start(), True)

        self.assertIn("Farfields\\far [1]", self.project.get_modeler().get_tree_items())
        self.project.select_tree_item("Farfields\\far [1]")
        plot = FarfieldPlot(self.project)
        plot.reset()
        plot.set_plot_type("3d")
        plot.set_plot_mode("directivity")
        plot.set_scale_linear(False)
        plot.plot()
        self.assertAlmostEqual(plot.get_max_value(), 1.76, delta=0.3)  # Short dipole

        self.assertIn("2D/3D Results\\E-Field\\e [1]", self.project.get_modeler().get_tree_items())
        self.project.select_tree_item("2D/3D Results\\E-Field\\e [1]")
        file = Path(folder, "e.txt")
        self.project.get_modeler().run_vba(
            f'With ASCIIExport\n.Reset\n.FileName "{file}"\n.Mode "FixedWidth"\n.Step 1\n.Execute\nEnd With')
        points = [tuple(map(float, line.split()[:3])) for line in file.read_text().splitlines()[2:]
                  if line.strip()]
        for axis in range(3):
            values = [point[axis] for point in points]
            self.assertAlmostEqual(min(values), low[axis], places=3)
            self.assertAlmostEqual(max(values), high[axis], places=3)

    def test_touchstone_export(self):
        import shutil
        import tempfile
        from cmath import exp, pi
        from py4cst.cst import Results
        from py4cst.cst.wrappers import DiscretePort, Solver, Touchstone, Units
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        path = str(Path(folder, "p.cst"))
        Units(self.project).set_geometry_unit("mm")
        Units(self.project).set_frequency_unit("GHz")
        self.project.set_solver_type("HF Time Domain")
        solver = Solver(self.project)
        solver.set_frequency_range(1, 10)
        solver.set_number_of_frequency_samples(10)
        for number, x in ((1, 0), (2, 2)):
            port = DiscretePort(self.project)
            port.reset()
            port.set_number(number)
            port.set_type("SParameter")
            port.set_impedance(50)
            port.set_point1((x, 0, 0))
            port.set_point2((x, 0, 8))
            port.create()
        self.project.save(path)
        self.assertIs(solver.start(), True)
        self.project.save(path)
        results = Results(path, allow_interactive=True).get_3d()
        # Two-port files list S11, S21, S12, S22
        expected = [results.get_result_item(f"1D Results\\S-Parameters\\S{name}").get_y_data()
                    for name in ("1,1", "2,1", "1,2", "2,2")]

        def export(name, *settings):
            touchstone = Touchstone(self.project)
            touchstone.reset()
            touchstone.set_file_name(str(Path(folder, name)))
            for method, *args in settings:
                getattr(touchstone, method)(*args)
            touchstone.write()
            lines = Path(touchstone.get_file_name()).read_text().splitlines()
            header = next(line for line in lines if line.startswith("#")).split()
            rows = [[float(value) for value in line.split()] for line in lines
                    if line.strip() and line.split()[0][0].isdigit()]
            return Path(touchstone.get_file_name()).suffix, header, rows, lines

        def pairs(row):
            return list(zip(row[1::2], row[2::2]))

        def polar(row):
            return [size * exp(1j * pi * angle / 180) for size, angle in pairs(row)]

        def assertClose(actual, wanted, places=4):
            for value, target in zip(actual, wanted):
                self.assertAlmostEqual(abs(value - target), 0, places)

        formats = Touchstone.Format
        suffix, header, rows, _ = export("default")
        self.assertEqual((suffix, header), (".s2p", ["#", "GHz", "S", "MA", "R", "50"]))
        self.assertEqual([row[0] for row in rows], list(range(1, 11)))
        for index, row in enumerate(rows):
            self.assertEqual(len(row), 9)
            assertClose(polar(row), [values[index] for values in expected])
        header, rows = export("real", ("set_format", formats.REAL_IMAGINARY))[1:3]
        self.assertEqual(header[3], "RI")
        assertClose([complex(*pair) for pair in pairs(rows[-1])], [values[-1] for values in expected])
        header, rows = export("db", ("set_format", formats.DB_PHASE))[1:3]
        self.assertEqual(header[3], "DB")
        assertClose([10 ** (size / 20) for size, _ in pairs(rows[-1])],
                    [abs(values[-1]) for values in expected])
        s11, s21, s12, s22 = (values[-1] for values in expected)
        scale = 50 / ((1 - s11) * (1 - s22) - s12 * s21)
        impedances = [scale * ((1 + s11) * (1 - s22) + s12 * s21), scale * 2 * s21,
                      scale * 2 * s12, scale * ((1 - s11) * (1 + s22) + s12 * s21)]
        header, rows = export("other", ("set_impedance", 75))[1:3]
        self.assertEqual(header[-1], "75")
        z11, z21, z12, z22 = impedances
        s11_75 = ((z11 - 75) * (z22 + 75) - z12 * z21) / ((z11 + 75) * (z22 + 75) - z12 * z21)
        assertClose(polar(rows[-1])[:1], [s11_75], 3)
        header, rows = export("as_is", ("set_impedance", 75), ("set_renormalize", False))[1:3]
        self.assertEqual(header[-1], "75")
        assertClose(polar(rows[-1]), [values[-1] for values in expected])
        for export_type, suffix in ((Touchstone.ExportType.Z, ".z2p"), (Touchstone.ExportType.Y, ".y2p")):
            result = export("matrix", ("set_export_type", export_type))
            self.assertEqual((result[0], result[1][2]), (suffix, export_type.value))
        rows = export("samples", ("set_number_of_samples", 4))[2]
        self.assertEqual([row[0] for row in rows], [1, 4, 7, 10])
        rows = export(
            "range", ("set_frequency_range", Touchstone.FrequencyRange.LIMITED), ("set_f_min", 2),
            ("set_f_max", 5), ("set_number_of_samples", 4))[2]
        self.assertEqual([row[0] for row in rows], [2, 3, 4, 5])
        lines = export("new", ("set_file_version", Touchstone.FileVersion.TOUCHSTONE_2))[3]
        self.assertTrue(any(line.startswith("[Version] 2.0") for line in lines), lines[:12])
        self.project.get_modeler().full_history_rebuild()

    def test_picks_find_the_right_points(self):
        import tempfile
        from py4cst.cst.wrappers import Circle, Curve, Cylinder, Line, Pick, Sphere, Wire
        self.brick("a", 0, 2)
        cylinder = Cylinder(self.project)
        cylinder.reset()
        cylinder.set_name("rod")
        cylinder.set_component("cell")
        cylinder.set_material("PEC")
        cylinder.set_axis(Cylinder.Axis.Z)
        cylinder.set_outer_radius(2)
        cylinder.set_inner_radius(0)
        cylinder.set_x_center(10)
        cylinder.set_y_center(0)
        cylinder.set_z_range(0, 5)
        cylinder.create()
        sphere = Sphere(self.project)
        sphere.reset()
        sphere.set_name("ball")
        sphere.set_component("cell")
        sphere.set_material("PEC")
        sphere.set_axis(Sphere.Axis.Z)
        sphere.set_center_radius(1)
        sphere.set_top_radius(0)
        sphere.set_bottom_radius(0)
        sphere.set_center((20, 0, 0))
        sphere.create()
        Curve(self.project).new_curve("curves")
        self.curve_shape(Line, "line", ("set_end_point_x", 0), ("set_end_point_y", -8))
        self.curve_shape(Circle, "circle", ("set_radius", 3), ("set_center_x", 30))
        wire = Wire(self.project)
        wire.reset()
        wire.set_name("wire")
        wire.set_folder_name("")
        wire.set_type(Wire.Type.CURVE_WIRE)
        wire.set_curve_name("curves:line")
        wire.set_radius(0.1)
        wire.set_material("PEC")
        wire.create()
        self.curve_shape(Line, "line", ("set_start_point_y", -10), ("set_end_point_y", -18))

        pick = Pick(self.project)

        def distance(point, center):
            return sum((p - c) ** 2 for p, c in zip(point, center)) ** 0.5

        def picked(method, *args):
            pick.clear_all_picks()
            getattr(pick, method)(*args)
            self.assertEqual(pick.get_number_of_picked_points(), 1, method)
            return pick.get_picked_point_coordinates_by_index(0)

        a, rod, ball = "cell:a", "cell:rod", "cell:ball"
        line, circle = "curves:line", "curves:circle"
        vertex = pick.get_vertex_id_from_point(a, (2, 0, 0))
        edge = pick.get_edge_id_from_point(a, (1, 0, 0))
        face = pick.get_face_id_from_point(a, (1, 0.5, 0))
        rod_top = pick.get_face_id_from_point(rod, (10.5, 0.2, 5))
        rod_edge = pick.get_edge_id_from_point(rod, (12, 0, 5))
        ball_face = pick.get_face_id_from_point(ball, (21, 0, 0))
        for method, args, point in (
                ("pick_endpoint_from_point", (a, (2, 0, 0)), (2, 0, 0)),
                ("pick_endpoint_from_id", (a, vertex), (2, 0, 0)),
                ("pick_midpoint_from_point", (a, (1, 0, 0)), (1, 0, 0)),
                ("pick_midpoint_from_id", (a, edge), (1, 0, 0)),
                ("pick_centerpoint_from_point", (a, (1, 0.5, 0)), (1, 0.5, 0)),
                ("pick_centerpoint_from_id", (a, face), (1, 0.5, 0)),
                ("pick_circlecenter_from_point", (rod, (12, 0, 5)), (10, 0, 5)),
                ("pick_circlecenter_from_id", (rod, rod_edge), (10, 0, 5)),
                ("pick_curve_endpoint_from_point", (line, (0, -18, 0)), (0, -18, 0)),
                ("pick_curve_midpoint_from_point", (line, (0, -14, 0)), (0, -14, 0)),
                ("pick_curve_midpoint_from_id", (line, 1), (0, -14, 0)),
                ("pick_curve_circlecenter_from_point", (circle, (33, 0, 0)), (30, 0, 0)),
                ("pick_curve_circlecenter_from_id", (circle, 1), (30, 0, 0)),
                ("pick_wire_endpoint_from_point", ("wire", (0, -8, 0)), (0, -8, 0))):
            with self.subTest(method=method):
                self.assertCoordinates(picked(method, *args), point, method)
        for method, args, center, radius in (
                ("pick_circlepoint_from_point", (rod, (12, 0, 5)), (10, 0, 5), 2),
                ("pick_circlepoint_from_id", (rod, rod_edge), (10, 0, 5), 2),
                *(("pick_extra_circlepoint_from_id", (rod, rod_edge, rod_top, index), (10, 0, 5), 2)
                  for index in range(3)),
                *(("pick_extra_spherepoint_from_id", (ball, ball_face, index), (20, 0, 0), 1)
                  for index in range(6)),
                *(("pick_curve_circlepoint_from_id", (circle, 1, index), (30, 0, 0), 3)
                  for index in range(4)),
                ("pick_curve_circlepoint_from_point", (circle, (33, 0, 0), 1), (30, 0, 0), 3)):
            with self.subTest(method=method, args=args):
                self.assertAlmostEqual(distance(picked(method, *args), center), radius, 4)
        for method, name, ids, ends in (
                ("pick_curve_endpoint_from_id", line, (1, 2), {-10, -18}),
                ("pick_wire_endpoint_from_id", "wire", (0, 1), {0, -8})):
            with self.subTest(method=method):
                self.assertEqual({round(picked(method, name, i)[1], 4) + 0.0 for i in ids}, ends)

        pick.clear_all_picks()
        pick.pick_edge_from_id(a, edge, vertex)
        self.assertEqual(tuple(pick.get_picked_edge_by_index(0)), (a, edge, vertex))
        pick.pick_face_from_id(a, face)
        self.assertEqual(tuple(pick.get_picked_face_by_index(0)), (a, face))
        self.assertAlmostEqual(pick.get_picked_face_area_by_index(0), 2)
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "triangles.txt")
            pick.export_face_triangles(path, 1.0, 0.1)
            self.assertGreater(os.path.getsize(path), 0)
        if "2024" not in self.interface.get_version():
            pick.clear_all_picks()
            pick.pick_all_edges(a)
            self.assertEqual(pick.get_number_of_picked_edges(), 12)

    def test_all_shapes_have_the_right_size(self):
        from math import pi
        from py4cst.cst.wrappers import (
            AnalyticalCurve, AnalyticalFace, Arc, Cone, Curve, ECylinder, Extrude, Rotate,
            Sphere, Torus, TraceFromCurve, Units, Wire)
        Units(self.project).set_geometry_unit("mm")

        def shape(cls, *settings, volume=None):
            obj = cls(self.project)
            obj.reset()
            obj.set_name(cls.__name__)
            obj.set_component("shapes")
            obj.set_material("PEC")
            for name, *args in settings:
                getattr(obj, name)(*args)
            obj.create()
            if volume is not None:
                self.assertAlmostEqual(
                    self.solid.query_method_float("GetVolume", f"shapes:{cls.__name__}") / volume,
                    1, 3, cls.__name__)

        center = (("set_x_center", 0), ("set_y_center", 0), ("set_z_center", 0))
        shape(Cone, ("set_axis", Cone.Axis.Z), ("set_bottom_radius", 2), ("set_top_radius", 1),
              *center[:2], ("set_z_range", 0, 3), volume=7 * pi)
        shape(Sphere, ("set_axis", Sphere.Axis.Z), ("set_center_radius", 2), ("set_top_radius", 0),
              ("set_bottom_radius", 0), ("set_center", (0, 0, 0)), volume=32 / 3 * pi)
        shape(Torus, ("set_axis", Torus.Axis.Z), ("set_outer_radius", 3), ("set_inner_radius", 1),
              *center, volume=4 * pi ** 2)
        shape(ECylinder, ("set_axis", ECylinder.Axis.Z), ("set_x_radius", 1),
              ("set_y_radius", 2), *center[:2], ("set_z_range", 0, 3), volume=6 * pi)
        shape(Extrude, ("set_mode", Extrude.Mode.POINT_LIST), ("set_height", 4),
              ("set_origin", (0, 0, 0)), ("set_u_vector", (1, 0, 0)), ("set_v_vector", (0, 1, 0)),
              ("set_first_point", (0, 0)), ("add_line_to", (2, 0)), ("add_line_relative", (0, 3)),
              ("add_line_to", (0, 3)), ("add_line_to", (0, 0)), volume=24)
        shape(Rotate, ("set_mode", Rotate.Mode.POINTLIST), ("set_start_angle_deg", 0),
              ("set_angle_deg", 180), ("set_height", 0), ("set_radius_ratio", 1),
              ("set_origin", (0, 0, 0)), ("set_r_vector", (1, 0, 0)), ("set_z_vector", (0, 0, 1)),
              ("set_first_point", (1, 0)), ("add_line_to", (2, 0)), ("add_line_to", (2, 1)),
              ("add_line_to", (1, 1)), ("add_line_to", (1, 0)), volume=1.5 * pi)
        shape(AnalyticalFace, ("set_law_x", "u"), ("set_law_y", "v"), ("set_law_z", "u*v"),
              ("set_param_range_u", 0, 1), ("set_param_range_v", 0, 1))
        self.assertTrue(self.solid.query_method_bool("DoesExist", "shapes:AnalyticalFace"))

        Curve(self.project).new_curve("arcs")
        arc = Arc(self.project)
        arc.reset()
        arc.set_name("arc")
        arc.set_curve("arcs")
        arc.set_orientation(Arc.Orientation.COUNTER_CLOCKWISE)
        for name, value in (("center_x", 0), ("center_y", 0), ("start_point_x", 5),
                            ("start_point_y", 0), ("end_point_x", 0), ("end_point_y", 5)):
            getattr(arc, f"set_{name}")(value)
        arc.set_angle_deg(90)
        arc.set_use_angle(True)
        arc.set_infinite_number_of_segments()
        arc.create()
        shape(TraceFromCurve, ("set_curve", "arcs:arc"), ("set_thickness", 0.1), ("set_width", 0.5),
              ("set_start_round", False), ("set_end_round", False), volume=2.5 * pi * 0.05)

        curve = AnalyticalCurve(self.project)
        curve.reset()
        curve.set_name("line")
        curve.set_curve("lines")
        curve.set_law_x("t")
        curve.set_law_y("0")
        curve.set_law_z("0")
        curve.set_parameter_range(0, 10)
        curve.create()
        wire = Wire(self.project)
        wire.reset()
        wire.set_name("wire")
        wire.set_folder_name("")
        wire.set_type(Wire.Type.CURVE_WIRE)
        wire.set_curve_name("lines:line")
        wire.set_radius(0.5)
        wire.set_material("PEC")
        wire.create()
        self.assertAlmostEqual(wire.get_length("wire"), 10, 3)
        self.project.get_modeler().full_history_rebuild()
        self.assertTrue(self.solid.query_method_bool("DoesExist", "shapes:TraceFromCurve"))

    def test_settings_cst_used_to_reject(self):
        from py4cst.cst.wrappers import (
            AsymptoticSolver, Boundary, IESolver, Material, Mesh, Monitor, Optimizer, ParameterSweep,
            Solver)
        project = self.project
        mesh, solver, optimizer = Mesh(project), Solver(project), Optimizer(project)
        mesh.enable_automesh_refine_at_pec_lines(2)
        mesh.disable_automesh_refine_at_pec_lines()
        mesh.set_surface_smoothing(3)
        solver.define_new_s_param_symmetries()
        solver.add_s_param(1, 2)
        IESolver(project).set_cma_mem_setting(IESolver.CmaMem.AUTO)
        optimizer.set_optimizer_type(Optimizer.OptimizerType.CLASSIC_POWELL)
        optimizer.set_mutation_rate(Optimizer.OptimizerType.GENETIC_ALGORITHM, 50)
        ParameterSweep(project).set_simulation_type(ParameterSweep.SimulationType.ASYMPTOTIC)
        for symmetry in Boundary.ThermalSymmetryType:
            Boundary(project).set_thermal_symmetry_x(symmetry)
        material = Material(project)
        material.reset()
        material.set_name("carriers")
        material.set_freq_type("all")  # CST crashes without it
        for prop in Material.ParticleProp:
            material.set_particle_property(prop)
        for species in Material.Species:
            material.set_lattice_scattering(species, 1000, 2)
            material.set_effective_mass_for_conductivity(species, 0.3)
        material.disable_se_plot_1d_deg()
        material.create()
        monitor = Monitor(project)
        monitor.reset()
        monitor.set_domain(Monitor.Domain.WAVELENGTH)
        monitor.flush_cache("Monitor domain")

        asymptotic = AsymptoticSolver(project)
        asymptotic.set_accuracy_level(AsymptoticSolver.AccuracyLevel.CUSTOM)
        asymptotic.set_solver_ray_density_per_lambda(12)
        asymptotic.set_solver_hotspot_angular_range_deg(30)
        asymptotic.set_mesh_curved(False)
        asymptotic.set_nearfield_partition_size(0.7)
        asymptotic.set_nearfield_exclusion_boundaries()
        self.assertEqual(
            project.query_vba('AsymptoticSolver.Get("NearfieldPartitionSize")'), "0.7")
        project.get_modeler().full_history_rebuild()

    def test_texts_keep_all_characters(self):
        self.assertEqual(
            self.project.query_vba("ChrW(937) & ChrW(345) & ChrW(8594) & ChrW(20013)"),
            "\u03a9\u0159\u2192\u4e2d")
        self.assertEqual(self.project.query_vba('""'), "")

    def test_quiet_mode_is_restored_when_a_script_ends(self):
        import subprocess
        env = self.interface.design_env
        # Connects to the CST of this test, never to another one that is open
        code = """import sys; sys.path.insert(0, sys.argv[1])
from py4cst.cst import Interface
from py4cst import installation_util
installation_util.load_win_cst_python_lib()
import cst.interface
original = cst.interface.DesignEnvironment
cst.interface.DesignEnvironment = type("Connect", (), {
    "__new__": lambda cls, mode: original.connect(int(sys.argv[2])),
    "StartMode": original.StartMode})
interface = Interface(start_mode=Interface.StartMode.Existing)
print("quiet", interface.is_in_quiet_mode())
if sys.argv[3] == "fail":
    raise SystemExit("failed")
"""
        source = str(Path(__file__).resolve().parents[1] / "src")
        try:
            for quiet in (False, True):
                for end in ("normal", "fail"):
                    env.set_quiet_mode(quiet)
                    result = subprocess.run(
                        [sys.executable, "-c", code, source, str(env.pid()), end],
                        timeout=60, capture_output=True, text=True)
                    self.assertIn("quiet True", result.stdout, result.stderr)
                    self.assertEqual(env.in_quiet_mode(), quiet, (end, result.stderr))
        finally:
            env.set_quiet_mode(True)

    def test_queries_see_what_vba_code_selected(self):
        from py4cst.cst.wrappers import Boundary, Curve, FarfieldPlot, Mesh, Pick, Solver, Units, WCS
        project = self.project
        add = project.get_modeler().add_to_history
        for name in ("one", "two"):
            add(f"curve {name}", f'Curve.NewCurve "{name}"')
        project.run_vba('n = Curve.StartCurveNameIteration("all")')
        curve = Curve(project)
        self.assertEqual({curve.get_next_curve_name(), curve.get_next_curve_name()}, {"one", "two"})
        for mode in ("gain", "directivity"):
            project.run_vba(f'FarfieldPlot.SetPlotMode "{mode}"')
            self.assertEqual(FarfieldPlot(project).query_method_str("GetPlotMode"), mode)
        for count in (1, 2):
            project.run_vba(f"Pick.PickPointFromCoordinates {count}, 0, 0")
            self.assertEqual(Pick(project).query_method_int("GetNumberOfPickedPoints"), count)
        for system in ("local", "global"):
            project.run_vba(f'WCS.ActivateWCS "{system}"')
            self.assertEqual(WCS(project).query_method_str("IsWCSActive"), system)
        for unit, factor in (("cm", 0.01), ("mm", 0.001)):
            project.run_vba(f'Units.Geometry "{unit}"')
            self.assertAlmostEqual(Units(project).query_method_float("GetGeometryUnitToSI"), factor)
        for kind in ("electric", "magnetic"):
            project.run_vba(f'Boundary.Xmin "{kind}"')
            self.assertEqual(Boundary(project).get_type_x_min().value, kind)
        for tolerance in (0.25, 0.5):
            project.run_vba(f"Mesh.FPBAGapTolerance {tolerance}")
            self.assertEqual(Mesh(project).query_method_float("GetFPBAGapTolerance"), tolerance)
        project.run_vba("Solver.FrequencyRange 2, 3")
        self.assertEqual(Solver(project).query_method_float("GetFmax"), 3)

    def test_signal_and_material_conversion_reach_cst(self):
        import itertools
        import shutil
        import tempfile
        from pathlib import Path
        from py4cst.cst.wrappers import Material, TimeSignal
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        self.project.save(str(folder / "p.cst"))
        points = folder / "map.txt"
        points.write_text("# Background: 1.0\nx [mm] y [mm] z [mm] Eps\n" + "-" * 40 + "\n" + "".join(
            f"{x} {y} {z} {1 + x}\n" for z, y, x in itertools.product((0, 1), repeat=3)))
        Material(self.project).convert_material_field(str(points), "converted")
        self.assertTrue(list(folder.rglob("converted.m3d")))
        signal = TimeSignal(self.project)
        signal.resample_excitation_signal("default", 0, 2, 0.01, "High Frequency")
        self.assertEqual(self.project.get_history_list_generator().history, [])
        with self.assertRaises(Exception):  # CST has really read the command
            signal.resample_excitation_signal("missing", 0, 2, 0.01, "High Frequency")

    def test_time_domain_solver_settings_are_accepted(self):
        from py4cst.cst.wrappers import Solver
        solver = Solver(self.project)
        solver.set_frequency_range(1, 10)
        for method in Solver.Method:
            solver.set_method(method)
        solver.set_method(Solver.Method.HEXAHEDRAL)
        for state in Solver.SubcycleState:
            solver.set_subgrid_cycle_state(state)
        solver.set_timestep_reduction(0.4)
        solver.set_number_of_subcycles(3)
        solver.set_subcycle_fill_limit(60)
        solver.set_eigenmode_solver_multi_level_passes(2)
        solver.add_stop_criterion("All S-Parameters", 0.02, 1, True)
        solver.remove_all_stop_criteria()
        solver.set_use_double_precision()
        solver.set_use_parallelization()
        solver.set_max_number_of_cpu_devices(2)
        solver.set_max_number_of_gpus(1)
        solver.set_use_remote_calculation(False)
        solver.set_use_sensitivity_analysis(False)
        solver.set_waveguide_broadband()
        solver.set_number_of_broadband_port_samples(5)
        solver.set_use_open_boundary_for_higher_modes()
        if "2024" not in self.interface.get_version():
            for excitation in Solver.ListedExcitation:
                solver.activate_excitation(excitation, "1", active=False)
            solver.add_to_excitation_list(Solver.ListedExcitation.PLANE_WAVE, "1")
            solver.set_excitation(Solver.ListedExcitation.PORT_MODE, "1", 1, -40, 2, 5)
            solver.set_excitation(Solver.ListedExcitation.PORT_MODE, "1", active=False)
            solver.reset_excitation_list()
            solver.set_phase_reference_frequency(Solver.PhaseReference.USER, 3)
            solver.set_phase_reference_frequency(Solver.PhaseReference.CENTER)
            for rule in Solver.FrequencySampleRule:
                solver.set_frequency_sample_rule(rule)
            for rule in Solver.LogFrequencySampleRule:
                solver.set_log_frequency_sample_rule(rule)
            for convention in Solver.SignConvention:
                solver.set_discrete_element_sign_convention(convention)
            solver.set_treat_surface_impedance_as_pec_full_deembedding()
        self.project.get_modeler().full_history_rebuild()

    def test_time_domain_solver_settings_take_effect(self):
        import shutil
        import tempfile
        from py4cst.cst import ResultModule, Results
        from py4cst.cst.wrappers import DiscretePort, Solver, Units
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        path = str(Path(folder, "p.cst"))
        Units(self.project).set_geometry_unit("mm")
        Units(self.project).set_frequency_unit("GHz")
        self.project.set_solver_type("HF Time Domain")
        solver = Solver(self.project)
        solver.set_frequency_range(1, 10)
        for number, x in ((1, 0), (2, 8)):
            port = DiscretePort(self.project)
            port.reset()
            port.set_number(number)
            port.set_type("SParameter")
            port.set_impedance(50)
            port.set_point1((x, 0, 0))
            port.set_point2((x, 0, 4))
            port.create()
        self.project.save(path)
        self.assertEqual(solver.get_time_step(), 0)

        def simulate():
            self.assertIs(solver.start(), True)
            self.project.save(path)
            results = Results(path, allow_interactive=True).get_3d()
            return {
                item.split("\\")[-1]:
                    [round(value, 4) for value in results.get_result_item(item).get_x_data()]
                for item in results.get_tree_items(ResultModule.ItemFilter.ZERO_D_ONE_D)
                if item.startswith("1D Results\\S-Parameters\\")}

        if "2024" in self.interface.get_version():
            samples = [1, 3.25, 5.5, 7.75, 10]
            solver.set_number_of_frequency_samples(5)
            solver.set_stimulation_by_port(1)
            solver.set_time_step_stability_factor(0.5)
            self.assertEqual(simulate(), {"S1,1": samples, "S2,1": samples})
            short_step = solver.get_time_step()
            self.assertGreater(short_step, 0)
            solver.reset()
            samples = simulate()
            self.assertEqual(set(samples), {"S1,1", "S2,1", "S1,2", "S2,2"})
            self.assertEqual((samples["S1,1"][0], samples["S1,1"][-1]), (1, 10))
            self.assertGreater(len(samples["S1,1"]), 100)
            self.assertAlmostEqual(solver.get_time_step() / short_step, 2, 2)
            return
        solver.set_stimulation_by_selected_port()
        solver.reset_excitation_list()
        solver.activate_excitation(Solver.ListedExcitation.PORT_MODE, "2")
        solver.set_frequency_sample_rule(Solver.FrequencySampleRule.STEP)
        solver.set_frequency_step(1)
        solver.set_number_of_log_frequency_samples(0)
        samples = [float(frequency) for frequency in range(1, 11)]
        self.assertEqual(simulate(), {"S1,2": samples, "S2,2": samples})
        solver.activate_excitation(Solver.ListedExcitation.PORT_MODE, "2", active=False)
        solver.set_excitation(Solver.ListedExcitation.PORT_MODE, "1", accuracy_db=-25)
        solver.set_frequency_sample_rule(Solver.FrequencySampleRule.SAMPLES)
        solver.set_number_of_frequency_samples(4)
        solver.set_additional_frequencies([2.25, 3.5])
        solver.set_use_additional_frequencies()
        samples = [1, 2.25, 3.5, 4, 7, 10]
        self.assertEqual(simulate(), {"S1,1": samples, "S2,1": samples})

    def test_solver_start_reports_success(self):
        import shutil
        import tempfile
        from py4cst.cst.wrappers import DiscreteFacePort, FDSolver, Pick, Solver, Units
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        Units(self.project).set_frequency_unit("GHz")
        self.project.set_solver_type("HF Time Domain")
        solver, fd_solver = Solver(self.project), FDSolver(self.project)
        solver.set_frequency_range(1, 10)
        self.brick("a", 0, 1)
        self.brick("b", 2, 3)
        self.project.save(f"{folder}\\p.cst")
        self.assertIs(solver.start(), False)  # No port yet
        self.assertIs(fd_solver.start(), False)
        pick, points = Pick(self.project), ((1, 0.5, 0), (2, 0.5, 0))
        pick.pick_edge_from_point("cell:a", points[0])
        pick.pick_edge_from_point("cell:b", points[1])
        port = DiscreteFacePort(self.project)
        port.reset()
        port.set_number(1)
        port.set_type("SParameter")
        port.set_impedance(50)
        port.set_pick_as_point1(points[0])
        port.set_pick_as_point2(points[1])
        port.create()
        self.assertIs(solver.start(), True)
        self.assertIs(fd_solver.start(), True)
        self.assertIn("S1,1", fd_solver.update_interpolation_settings("1D Results/S-Parameters"))

    def test_queries_and_settings_with_required_arguments(self):
        from py4cst.cst.wrappers import FDSolver, Material, Mesh, Monitor, Optimizer
        material = Material(self.project)
        names = [material.get_name_of_material_from_index(i)
                 for i in range(material.get_number_of_materials())]
        self.assertIn("PEC", names)
        mesh = Mesh(self.project)
        for mesher, threads in (("Hex", 3), ("Tet", 2)):
            mesh.set_parallel_mesher_mode(mesher, "user-defined")
            mesh.set_max_number_of_parallel_mesher_threads(mesher, threads)
            self.assertEqual(mesh.get_parallel_mesher_mode(mesher).lower(), "user-defined")
            self.assertEqual(mesh.get_max_parallel_mesher_threads(mesher), threads)
        self.brick("colored", 0, 1)
        self.solid.set_use_individual_color("cell:colored")
        self.solid.set_use_individual_color("cell:colored", False)
        with self.assertRaises(Exception):
            self.solid.set_use_individual_color("cell:missing")
        solver = FDSolver(self.project)
        solver.reset_sweep_consider_list()
        solver.consider_sweep_s_param(2, 1, 1, 1)
        Optimizer(self.project).set_accuracy(0.02)
        Monitor(self.project).export("1", "unused.nfs", True)
        self.project.get_modeler().full_history_rebuild()

    def test_rejected_commands_do_not_block_the_next_ones(self):
        with self.assertRaisesRegex(Exception, "NoSuchMaterial"):
            self.brick("bad", 0, 1, "NoSuchMaterial")
        self.brick("good", 0, 1)
        self.assertAlmostEqual(self.volume("cell:good"), 1)
        self.assertEqual(self.solid.query_method_int("GetNumberOfShapes"), 1)
        self.project.get_modeler().full_history_rebuild()
        self.assertEqual(self.solid.query_method_int("GetNumberOfShapes"), 1)

    def test_optimizer_settings_are_accepted(self):
        from py4cst.cst.wrappers import Optimizer
        optimizer, types = Optimizer(self.project), Optimizer.OptimizerType
        genetic, simplex = types.GENETIC_ALGORITHM, types.NELDER_MEAD_SIMPLEX
        optimizer.set_generation_size(genetic, 20)
        optimizer.set_max_number_of_iterations(genetic, 20)
        optimizer.set_initial_distribution(genetic, Optimizer.DistributionType.LATIN_HYPER_CUBE)
        optimizer.set_goal_function_level(genetic, 0.1)
        optimizer.set_mutation_rate(genetic, 50)
        optimizer.set_use_max_number_of_evaluations(simplex)
        optimizer.set_max_number_of_evaluations(simplex, 30)
        optimizer.set_use_pre_def_point_in_init_distribution(simplex)
        optimizer.set_domain_accuracy(types.TRUST_REGION, 0.02)
        optimizer.set_sigma(types.CMAES, 0.4)
        self.project.get_modeler().full_history_rebuild()

    def test_delete_port_flag_of_lumped_face_element(self):
        from py4cst.cst.wrappers import DiscreteFacePort, LumpedFaceElement, Pick
        self.brick("a", 0, 1)
        self.brick("b", 2, 3)
        pick, points = Pick(self.project), ((1, 0.5, 0), (2, 0.5, 0))
        for number, delete in ((1, False), (2, True)):
            with self.subTest(delete=delete):
                for cls in (DiscreteFacePort, LumpedFaceElement):
                    pick.pick_edge_from_point("cell:a", points[0])
                    pick.pick_edge_from_point("cell:b", points[1])
                    item = cls(self.project)
                    item.reset()
                    if cls is DiscreteFacePort:
                        port = item
                        port.set_number(number)
                        port.set_type("SParameter")
                        port.set_impedance(50)
                    else:
                        self.assertIsNotNone(port.get_properties(number))
                        item.set_name(f"R{number}")
                        item.set_type("RLCSerial")
                        item.set_resistance(50)
                        item.set_port_name(str(number))
                        item.set_delete_port(delete)
                    item.set_pick_as_point1(points[0])
                    item.set_pick_as_point2(points[1])
                    item.create()
                self.assertEqual(port.get_properties(number) is None, delete)

    def test_eigenmode_frequency_target(self):
        import shutil
        import tempfile
        from py4cst.cst.wrappers import Boundary, Brick, EigenmodeSolver, Mesh, Solver, Units
        # Modes of the empty box 20 mm x 15 mm x 10 mm in GHz
        for target, modes in ((None, (12.49, 16.76)), (15, (16.76, 18.02))):
            with self.subTest(target=target):
                folder = tempfile.mkdtemp()
                # CST can keep the folder open for a while after closing the project
                self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
                project = self.interface.new_microwave_studio_project()
                try:
                    project.save(f"{folder}\\box.cst")
                    project.set_solver_type("HF Eigenmode")
                    self.assertIs(EigenmodeSolver(project).start(), False)  # Nothing to solve yet
                    units, boundary = Units(project), Boundary(project)
                    units.set_geometry_unit("mm")
                    units.set_frequency_unit("GHz")
                    for side in ("x_min", "x_max", "y_min", "y_max", "z_min", "z_max"):
                        getattr(boundary, f"set_type_{side}")("electric")
                    project.set_solver_type("HF Eigenmode")
                    Solver(project).set_frequency_range(0, 30)
                    box = Brick(project)
                    box.reset()
                    box.set_name("box")
                    box.set_component("cell")
                    box.set_material("Vacuum")
                    box.set_x_range(0, 20)
                    box.set_y_range(0, 15)
                    box.set_z_range(0, 10)
                    box.create()
                    Mesh(project).set_mesh_type("Tetrahedral")
                    solver = EigenmodeSolver(project)
                    solver.reset()
                    solver.set_mesh_type("Tetrahedral Mesh")
                    solver.set_method_type("Classical (Lossless)", "Tet")
                    solver.set_number_of_modes(2)
                    solver.set_frequency_target(target)
                    self.assertIs(solver.start(), True)
                    for index, expected in enumerate(modes, 1):
                        self.assertAlmostEqual(
                            solver.get_mode_frequency_in_hz(index) / 1e9, expected, delta=0.05)
                finally:
                    project.close()

    def test_store_closed_project_in_archive(self):
        import shutil
        import tempfile
        folder = tempfile.mkdtemp()
        # CST can still use the folder for a moment after the project is closed
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        path = Path(folder, "say 1.cst")
        other = self.interface.new_microwave_studio_project()
        other.save(str(path))
        other.close()
        self.assertTrue(path.with_suffix("").is_dir())
        size = path.stat().st_size
        self.project.store_in_archive(str(path))
        self.assertGreater(path.stat().st_size, size)
        self.assertTrue(path.with_suffix("").is_dir())
        self.project.store_in_archive(str(path), delete_project_folder=True)
        self.assertFalse(path.with_suffix("").exists())
        reopened = self.interface.open_project(str(path))
        self.assertEqual(Path(reopened.get_file_name()).name, path.name)
        reopened.close()

    def test_modeler_gives_no_deprecation_warning(self):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            self.assertIsNotNone(self.project.get_modeler())

    def test_result_filter_is_accepted(self):
        import tempfile
        from py4cst.cst import ResultModule, Results
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "results.cst")
            other = self.interface.new_microwave_studio_project()
            other.save(str(path))
            other.close()
            items = Results(str(path)).get_3d().get_tree_items(ResultModule.ItemFilter.ZERO_D_ONE_D)
            self.assertIsInstance(items, list)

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

    def test_loft_between_two_faces_rebuild(self):
        from py4cst.cst.wrappers import Brick, Loft, Pick
        brick = Brick(self.project)
        for name, half, z_range in (("small", 1, (0, 1)), ("large", 2, (4, 5))):
            brick.reset()
            brick.set_name(name)
            brick.set_component("cell")
            brick.set_material("PEC")
            brick.set_x_range(-half, half)
            brick.set_y_range(-half, half)
            brick.set_z_range(*z_range)
            brick.create()
        pick = Pick(self.project)
        pick.pick_face_from_point("cell:small", (0, 0, 1))
        pick.pick_face_from_point("cell:large", (0, 0, 4))
        loft = Loft(self.project)
        loft.reset()
        loft.set_name("loft")
        loft.set_component("cell")
        loft.set_material("PEC")
        loft.set_tangency(0)
        loft.create()
        self.assertAlmostEqual(self.volume("cell:loft"), 28)  # Frustum: 3 / 3 * (4 + 8 + 16)
        self.project.get_modeler().full_history_rebuild()
        self.assertAlmostEqual(self.volume("cell:loft"), 28)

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
