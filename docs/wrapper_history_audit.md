# Wrapper history audit

The mapping generator now defaults `save_history` to **true**, matching
`VBAObjWrapper`. An omitted flag no longer inserts `set_save_history(False)`.
All 55 wrapper mappings were reviewed and regenerated locally. Generated files
remain gitignored; the generator and mappings are the source of truth.

Creation wrappers such as Brick, Material, Sphere, Cylinder, ports and monitors
retain their existing `cache` / `flush_cache` lifecycles. Ordinary calls such as
`brick.create()` now record the preceding setters and execution in one entry.
No extra `cache_method("Create")` or project flush is needed.

Model and solver configuration commands without `cache` create immediate history
entries. Query and return-value methods continue to execute directly. Solver
launches and selected runtime/display/export/iteration commands explicitly use
`record_history = false`, so they do not run again during history replay. The
FarfieldPlot opt-out is preserved; PostProcess1D now explicitly opts out because
it operates on results rather than constructing the model.

## Ordering corrections and exceptions

- Material's nine noncached table/list configuration methods are now cached with
  the other material setters. This prevents them from executing before a queued
  Reset or appearing in a different history entry from Material.Create.
- Monitor.Reset is now cached with its setters. ChangeSubVolumeSampling stays
  direct. ChangeSubVolumeSamplingToHistory also stays direct: that native API
  explicitly supplies its own history-writing behavior.
- Component Hide/Show commands and WCS workplane display/snap settings stay direct.
- Solver Start, optimizer/sweep Start, HF auxiliary calculations/filter/AKS
  actions, FD result export/interpolation updates, mesh generation/update/view
  actions, STL.Write and name-iteration helpers stay direct.
- STL import setup and Read now use the default recording path; Write remains
  direct to avoid exporting files again on rebuild. Replaying an STL import still
  requires the original file to exist.
- Solid selection/state-dependent and display/mesh exceptions from the geometry
  audit remain direct. A default-true wrapper does not override these exceptions.
- Pick and WCS model commands use their existing recording path with the corrected
  default; callers remain responsible for recording selection/frame setup needed
  by subsequent operations.

`set_save_history(False)` still opts a wrapper into immediate execution. Set it
before configuring the object, not just before Create. Explicit batches can use public execution methods with flush_cache=None, or native
names with cache_method, followed by one project flush. Direct calls
and queries do not flush user-managed batches: explicitly flush first when they
need to see queued work. See [geometry history policy](geometry_history.md).

This intentionally changes the default behavior for wrappers that omitted the
flag: geometry, materials and model settings are now recorded. It can increase
history size and execution time. Existing positional arguments and return values are unchanged; cached methods
now additionally accept the keyword-only flush_cache option documented below. Some native
APIs rely on external files, picks, solver state or result data; reviewing their
dispatch does not establish complete CST replay support for every method.

## Complete mapping inventory

Counts reflect mapping definitions, including Python overloads. "Immediate
history" counts noncached, nonquery methods using record_method when enabled.
The full-wrapper opt-outs execute those methods directly instead. Per-method
explicit direct exceptions are listed by Python name.

| Mapping / native object | History enabled | Cached | Auto flush | Queries | Immediate history | Explicit direct methods |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| `ads_cosimulation` / `ADSCosimulation` | yes | 0 | 0 | 0 | 5 | - |
| `align` / `Align` | yes | 0 | 0 | 0 | 9 | - |
| `analytical_curve` / `AnalyticalCurve` | yes | 8 | 1 | 0 | 0 | - |
| `analytical_face` / `AnalyticalFace` | yes | 10 | 1 | 0 | 0 | - |
| `anchorpoint` / `Anchorpoint` | yes | 0 | 0 | 4 | 8 | - |
| `arc` / `Arc` | yes | 15 | 1 | 0 | 0 | - |
| `asymptotic_solver` / `AsymptoticSolver` | yes | 0 | 0 | 1 | 39 | - |
| `background` / `Background` | yes | 0 | 0 | 0 | 14 | - |
| `boundary` / `Boundary` | yes | 0 | 0 | 18 | 58 | - |
| `brick` / `Brick` | yes | 8 | 1 | 0 | 0 | - |
| `component` / `Component` | yes | 0 | 0 | 2 | 4 | `hide`, `show`, `hide_selected`, `show_selected`, `hide_unselected`, `show_unselected`, `hide_all`, `show_all`, `hide_all_ports`, `show_all_ports`, `hide_all_field_sources`, `show_all_field_sources`, `hide_all_lumped_elements`, `show_all_lumped_elements`, `hide_all_wires`, `show_all_wires`, `hide_all_dielectric`, `show_all_dielectric`, `hide_all_metals`, `show_all_metals` |
| `cone` / `Cone` | yes | 16 | 1 | 0 | 0 | - |
| `curve` / `Curve` | yes | 0 | 0 | 4 | 7 | `start_curve_name_iteration` |
| `cylinder` / `Cylinder` | yes | 16 | 1 | 0 | 0 | - |
| `discrete_face_port` / `DiscreteFacePort` | yes | 25 | 2 | 1 | 1 | - |
| `discrete_port` / `DiscretePort` | yes | 24 | 2 | 6 | 1 | - |
| `eigenmode_solver` / `EigenmodeSolver` | yes | 0 | 0 | 15 | 26 | - |
| `elliptical_cylinder` / `ECylinder` | yes | 17 | 1 | 0 | 0 | - |
| `extrude` / `Extrude` | yes | 29 | 2 | 0 | 0 | - |
| `farfield_plot` / `FarfieldPlot` | no (explicit) | 0 | 0 | 31 | 84 | - |
| `farfield_source` / `FarfieldSource` | yes | 13 | 1 | 1 | 2 | - |
| `fd_solver` / `FDSolver` | yes | 0 | 0 | 1 | 88 | `start`, `update_interpolation_settings`, `export_mor_solution` |
| `field_source` / `FieldSource` | yes | 0 | 0 | 1 | 19 | - |
| `floquet_port` / `FloquetPort` | yes | 0 | 0 | 9 | 19 | - |
| `group` / `Group` | yes | 0 | 0 | 0 | 9 | - |
| `hf_solver` / `Solver` | yes | 0 | 0 | 14 | 127 | `calculate_zy_matrices`, `calculate_vswr`, `start`, `start_ar_filter`, `reset_aks`, `start_aks` |
| `ie_solver` / `IESolver` | yes | 0 | 0 | 0 | 23 | - |
| `layer_stacking` / `LayerStacking` | yes | 0 | 0 | 0 | 7 | - |
| `loft` / `Loft` | yes | 6 | 0 | 0 | 0 | - |
| `lumped_element` / `LumpedElement` | yes | 30 | 3 | 3 | 8 | `start_name_iteration` |
| `lumped_face_element` / `LumpedFaceElement` | yes | 27 | 2 | 0 | 6 | - |
| `material` / `Material` | yes | 313 | 4 | 22 | 5 | - |
| `mesh` / `Mesh` | yes | 0 | 0 | 13 | 81 | `set_connectivity_check`, `update`, `force_update`, `calculate_matrices`, `set_view_mesh_mode` |
| `mesh_adaption_3d` / `MeshAdaption3D` | yes | 0 | 0 | 0 | 39 | - |
| `mesh_settings` / `MeshSettings` | yes | 0 | 0 | 0 | 71 | - |
| `mesh_shapes` / `MeshShapes` | yes | 8 | 4 | 0 | 6 | - |
| `monitor` / `Monitor` | yes | 40 | 6 | 8 | 2 | `change_subvolume_sampling`, `change_subvolume_sampling_to_history` |
| `optimizer` / `Optimizer` | yes | 0 | 0 | 7 | 48 | `start` |
| `parameter_sweep` / `ParameterSweep` | yes | 0 | 0 | 0 | 12 | `start` |
| `pick` / `Pick` | yes | 0 | 0 | 5 | 31 | - |
| `plane_wave` / `PlaneWave` | yes | 0 | 0 | 7 | 12 | - |
| `port` / `Port` | yes | 35 | 2 | 17 | 3 | - |
| `post_process_1d` / `PostProcess1D` | no (explicit) | 0 | 0 | 0 | 10 | - |
| `rotate` / `Rotate` | yes | 32 | 2 | 0 | 0 | - |
| `solid` / `Solid` | yes | 10 | 10 | 0 | 0 | `set_use_individual_color`, `change_individual_color`, `set_fast_model_update`, `set_shape_visualization_accuracy2`, `set_shape_visualization_offset`, `attach_active_wcs`, `blend_edge`, `chamfer_edge1_deg`, `chamfer_edge2_deg`, `slice_shape`, `thicken_sheet_advanced`, `shell_advanced`, `fillup_space_advanced`, `move_selected_face`, `move_selected_planar_face`, `offset_selected_faces`, `remove_selected_faces`, `set_selected_face_radius`, `set_mesh_step_width`, `set_mesh_extend_width`, `set_automesh_fixpoints`, `set_material_based_refinement`, `set_mesh_properties`, `set_use_for_simulation`, `set_use_thin_sheet_mesh_for_shape`, `set_mesh_refinement` |
| `solver_parameter` / `SolverParameter` | yes | 0 | 0 | 0 | 7 | - |
| `sphere` / `Sphere` | yes | 12 | 1 | 0 | 0 | - |
| `stl` / `STL` | yes | 0 | 0 | 0 | 12 | `write` |
| `time_signal` / `TimeSignal` | yes | 27 | 1 | 1 | 2 | - |
| `torus` / `Torus` | yes | 13 | 1 | 0 | 0 | - |
| `trace_from_curve` / `TraceFromCurve` | yes | 11 | 1 | 0 | 0 | - |
| `transform` / `Transform` | yes | 40 | 13 | 0 | 0 | - |
| `units` / `Units` | yes | 0 | 0 | 10 | 4 | - |
| `wcs` / `WCS` | yes | 0 | 0 | 9 | 12 | `set_workplane_size`, `set_workplane_raster`, `set_workplane_snap`, `set_workplane_autoadjust`, `set_workplane_snap_autoadjust`, `set_workplane_autosnap_factor`, `set_workplane_snap_raster` |
| `wire` / `Wire` | yes | 31 | 2 | 3 | 14 | - |

## Validation

Run `python -m unittest discover -s tests -v` for non-CST tests. The suite generates
classes from every mapping in memory, checks constructor defaults and dispatch,
and exercises Brick/Material/Monitor ordering plus manual batches and opt-outs.

Regenerate local wrappers after updating source:

```powershell
python tools/generate_vba_wrappers.py vba_mappings src/py4cst/cst/wrappers
```

The generator replaces generated .py files in that directory. Restart the Python
process or IDE kernel after regeneration so imported classes are refreshed.

The opt-in CST integration suite uses default Brick.create() and Material.create()
without enabling history manually. It checks dielectric material/brick rebuild,
Booleans, copy placement, rotation, manual batches, direct execution and a two-level
Menger rebuild. Use a CST-supported Python with `PY4CST_RUN_CST=1` to run
`tests/test_cst_geometry_integration.py -v`; it opens its own new session/projects.
All 55 wrappers receive generation/dispatch checks, not full CAD integration
coverage. Non-geometry solvers, result processing, selection-dependent APIs and
external-file imports still need domain-specific CST validation.

### Executed results (2026-11-11)

- All 55 mappings regenerated and their classes compiled and instantiated.
- 16 non-CST regression tests passed on Python 3.14.3, including every method's
  mapped record/cache/direct/query dispatch and all constructor history defaults.
- All six CST 2024 integration tests passed under Python 3.9. These now use the
  public Brick wrapper for every seed, and include the ceramic Material helper
  setup from geom4.py. Default Material/Brick creation survives full history
  rebuild. The Menger model has volumes 20 and 400 before and after rebuild.
- Booleans, copy positioning, rotation, explicit batching and save_history=False
  also passed their CST checks. `git diff --check` passed.

The external geom4.py script was inspected but not modified or executed (its
order-four model is much larger than the integration smoke model).

## Per-call flush overrides

Every generated VBA method accepts a keyword-only `flush_cache: Optional[str]`.
The default is the mapping's flush_cache title, or None when it is omitted.
Existing calls retain their mapped behavior. This replaces the proposed boolean
flush option; a separate boolean and title are unnecessary.

```python
brick.create()                            # Default title: "Create Brick"
brick.create(flush_cache=None)            # Queue without flushing
brick.create(flush_cache="Initial cell")  # Flush using a custom title
solid.perform_add_operation("cell:a", "cell:b", flush_cache=None)
project.generate_history_list_from_cache("Combined geometry")
```

For cached methods, a string flushes the shared cache after enqueueing the native
command. None leaves it queued. Setters also accept custom titles, e.g.
`brick.set_name("Cell", flush_cache="Setup")`. This does not synthesize Create;
it executes whatever VBA is currently queued across all wrappers.

For noncached commands and queries, a string flushes pending work before dispatch,
so the call sees the updated model. None leaves the cache untouched. Return values
and direct/history dispatch remain unchanged. For example,
`component.does_exist("cell", flush_cache="Pending geometry")` executes queued
work before asking CST. The title names that flushed batch; it does not rename a
separate entry produced by a noncached record_method call.

Only None disables flushing; an empty string is still a title and retains the
history generator's numeric suffix and per-Project ID. Flushing an empty cache
adds no history entry. The mapping may now also
specify preflush defaults for noncached methods and queries. No native arguments
include this wrapper-only keyword. With save_history=False, flushing is a no-op
and geometry commands execute directly regardless of this option.

No override persists between calls. Native-name cache_method batching and explicit
project flushes remain supported. Restart Python after regenerating wrappers.

Optional-title override validation: 24 non-CST tests passed, including every
generated signature, custom titles, None, empty-string titles, query preflushes,
mapping defaults and direct-mode behavior. The updated CST rotation/manual-batch
test also passed with flush_cache=None and a full history rebuild. The other five
CST tests were not rerun for this API-only revision.

## Per-call cache overrides

Every generated VBA method also accepts keyword-only `cache: bool`, defaulting
to its mapping's cache value (False if omitted). Overrides apply to one call.

```python
component.create("cell", cache=True, flush_cache=None)  # Queue an ordinarily immediate command
brick.create(cache=True, flush_cache="Build")          # Queue, then flush the shared batch
brick.set_name("Cell", cache=False, flush_cache=None)  # Record/execute immediately
```

Caching and history saving are separate controls. cache=False uses the existing
immediate record_method path for history-capable commands; save_history=False
makes both cache choices execute directly without recording. For cache=False,
any requested flush occurs BEFORE the immediate command. Its own immediate entry
keeps its existing native-method title. For cache=True, flushing occurs AFTER
queueing the command. Neither override changes the other parameter's default:
`brick.create(cache=True)` still flushes under its mapped title; use
`flush_cache=None` when deferring it.

Queries and methods explicitly marked record_history=False accept cache=False
but reject cache=True with ValueError before flushing or dispatching. This keeps
return values synchronous and prevents runtime/display/selection exceptions from
silently becoming replayed commands. Native cache_method remains available for
advanced callers intentionally assembling their own replayable VBA.

As before, immediate calls with no flush may overtake pending commands. Explicitly
flush first if they depend on pending setters. Both cache and flush_cache are
wrapper-only keywords and are never sent to VBA.

Cache-override validation: 30 non-CST tests passed, covering all generated
defaults, both override directions, preflush ordering, restricted methods and
history-disabled execution. A CST 2024 test also passed: queue Component.New via
cache=True with Brick creation, rename via cache=False, then rebuild history and
verify the renamed solid retains unit volume. Other CST tests were not rerun
for this cache-override revision.
