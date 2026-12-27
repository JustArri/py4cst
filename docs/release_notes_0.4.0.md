# py4cst 0.4.0 (draft)

This version supports CST Studio Suite 2027 next to 2024, fixes many commands that CST rejected or
lost without an error, and adds curves, solid queries, picks and solver settings.

Some scripts written for 0.3.3 need changes. Please read the next two sections before you update.

## Scripts you may need to change

### Removed

| Removed | Use instead |
|---|---|
| `Modeler.report_vba()` and the other `report_*` methods of `Modeler` | `query_vba()`, `query_function()` or `query_method()` of `Project`. They return the value directly and no longer write it to the CST message log. |
| `ResultModule.ItemFilter.ZERO_D` and `ONE_D` | `ItemFilter.ZERO_D_ONE_D`. CST rejected the old ones. |
| `ParameterSweep.SimulationType.ASYMTOTIC` | `ASYMPTOTIC` |
| `IESolver.CmaMem.CUSTOM` | `AUTO` |
| `Boundary.ThermalSymmetryType.EXPANDED_OPEN` | Nothing, CST has no such symmetry |

`Project.report_information()`, `report_warning()` and `report_error()` are still there.

### Picks of ports and lumped elements need coordinates

`set_pick_as_point1()` and `set_pick_as_point2()` of `DiscretePort`, `DiscreteFacePort`,
`LumpedElement` and `LumpedFaceElement` now take the coordinates of the picked point or edge:

```python
port.set_pick_as_point1((1, 0, 0))
port.set_pick_as_point2((2, 0, 0))
```

Calls without coordinates still work, but give a warning. CST may then report "The length of the
port must not be zero" when it opens the saved project. Projects saved with older versions of
py4cst can have this problem too. Create them again to fix it.

### Changed arguments

CST rejected most of these calls in their old form.

| Method | Now |
|---|---|
| `Mesh.set_surface_smoothing` | takes a level (`int`) instead of `True` or `False` |
| `Mesh.get_parallel_mesher_mode`, `get_max_parallel_mesher_threads` | need the mesher type |
| `Wire.set_mesh_extendwidth`, `set_use_for_simulation` and the mesh refinement methods | the wire name comes first |
| `Solid.set_use_individual_color` | the solid name comes first |
| `Curve.delete_curve_item_segment(curve_name, item_name, edge_id)` | needs the item name |
| `Curve.get_number_of_points` | needs the item name |
| `DiscreteFacePort.get_properties` | needs the port number |
| `FDSolver.consider_sweep_s_param(port_out, mode_out, port_in, mode_in)` | needs the input port |
| `Material.get_name_of_material_from_index` | needs the index |
| `Optimizer.set_accuracy` | takes only the accuracy, without the optimizer type |

If you use enums, their new values need no change. If you pass text, use `'Zmin'` and `'Zmax'` for
Floquet ports, `'Classic_Powell'` for the optimizer, and `'Electron'` and `'Hole'` for particles.

### Missing materials and ports

- `Material.get_epsilon()`, `get_mu()`, `get_rho()` and similar methods always return the value. If
  the material doesn't exist, they raise an error instead of returning `None`.
- `get_properties()` of discrete ports returns `None` if the port doesn't exist.

### Characters that CST can't store

CST keeps texts in the Windows code page, and CST 2024 silently replaces all other characters.
py4cst now raises a `ValueError` that shows the character.

## Results that can change without an error

These scripts keep running, but CST now gets what they ask for:

- **Solver type:** `Project.set_solver_type()` is recorded in the history. Before, a history rebuild
  switched back to the time domain solver.
- **Changes of solids:** blends, chamfers, shells, thickening, slicing, face operations, colors, and
  the mesh and simulation settings of solids are recorded in the history. Before, the next history
  rebuild lost them.
- **Lofts:** `Loft.create()` creates the loft. Before, nothing happened.
- **Asymptotic solver:** `set_field_source_phasor()` sends the phase in degrees, as CST expects.
  Before, it sent radians. You still pass the same complex number.
- **Eigenmode solver:** `set_lower_bound_for_q()` did the opposite of what you asked: a value
  switched the limit off. `set_frequency_target()` with a value now switches the target on.
- **Optimizer:** ten settings, such as the number of iterations and the generation size, reach CST
  with their arguments in the right order.
- **Rejected commands:** if CST rejects a group of commands, py4cst drops the group and raises the
  error. Before, the commands stayed in the queue and made all later ones fail too. After an error,
  send the whole group again, starting with `reset()`.

## CST versions

- py4cst finds CST in `Program Files` as well as in `Program Files (x86)`.
- By default it uses the newest installed version that supports your Python version. If you have
  several versions, choose one with `Interface(2024)`.
- `Results` uses the installed version that can read the project. CST reads only results saved by the
  same or the previous version, so CST 2027 can't read those of CST 2024.
- One Python process can use only one CST version. py4cst warns if you ask for another one.
- When a script ends, CST leaves quiet mode, so it shows its dialogs again. If CST was already open
  in quiet mode, it stays in it.

## New

- **Curves:** `Line`, `Circle`, `Ellipse`, `Rectangle`, `Polygon`, `Polygon3D` and `Spline`
- **Curve tools:** `BlendCurve` rounds corners, `ChamferCurve` cuts them, and `TrimCurves` cuts curves
  where they cross
- **Curves to solids:** `ExtrudeCurve`, `CoverCurve` and `SweepCurve`
- **`Solid`:** volume, mass, area, bounding box, points, material and other queries
- **`Pick`:** picks by ID or position, and the coordinates, edges and faces that are picked
- **`Curve`:** length, names and coordinates along a curve
- **`Solver`:** 30 methods of the time domain solver, such as the excitation list, frequency samples,
  subcycles, hardware settings and the time step
- **`AsymptoticSolver`:** 40 detailed settings, used by CST with `AccuracyLevel.CUSTOM`
- **`Material.set_freq_type()`:** call it after `reset()` before you set particle or secondary
  emission properties, because CST can crash without it
- `start()` of the time domain and frequency domain solvers returns whether it succeeded.
- Name iterations return the number of items, and `Mesh.add_automesh_fixpoint_from_id()` returns the
  ID.

Some of the new methods need CST 2027. Their descriptions say so. For `Solver` these are:

- `reset_excitation_list`, `activate_excitation`, `add_to_excitation_list`, `set_excitation`
- `set_frequency_sample_rule`, `set_log_frequency_sample_rule`, `set_frequency_step`
- `set_additional_frequencies`, `set_use_additional_frequencies`
- `set_phase_reference_frequency`, `set_discrete_element_sign_convention`
- `set_treat_surface_impedance_as_pec_full_deembedding`

## Known limits

- After `BlendCurve` or `ChamferCurve` creates a corner, CST numbers the edges of that curve item
  again. For outlines with several corners, use separate lines.
- CST can crash if the corner point given to `BlendCurve` or `ChamferCurve` belongs to neither edge.
- There are no classes for edge curves, lofted curves and helices yet.
- Functions for PCB projects were not checked for this version.

## Tested with

CST Studio Suite 2024.5 with Python 3.9 and CST Studio Suite 2027.1 with Python 3.14.
