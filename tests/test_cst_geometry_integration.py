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
        if "2024" not in self.interface.get_version():  # CST 2024 has no SetMutationRate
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
                    project.get_modeler().run_solver()
                    for index, expected in enumerate(modes, 1):
                        self.assertAlmostEqual(
                            solver.get_mode_frequency_in_hz(index) / 1e9, expected, delta=0.05)
                finally:
                    project.close()

    def test_store_closed_project_in_archive(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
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
