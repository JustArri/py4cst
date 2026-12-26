# Geometry history policy and CST verification

Solid and Transform now explicitly enable `save_history` in their mappings.
Previously both omitted the flag, and `get_param_save_history()` returned None;
the generator interpreted that as false and emitted `set_save_history(False)`.
The follow-up audit fixes that generator default for all wrappers; see
[the complete wrapper audit](wrapper_history_audit.md) for exceptions and scope.

## Dispatch and ordering

`cache = true` generates `cache_method(...)`; `flush_cache = 'title'` then
generates `flush_cache('title')`. CST executes the resulting VBA through
`Modeler.add_to_history`, rather than executing it first and recording it again.
Arguments and native calls are unchanged. The existing HistoryItem serializer
and CST AddToHistory path are retained; measured replay checks are described below.
Entry titles receive the existing numeric suffix and an ID, e.g.
`Solid: Add:0 [3f9a1c]`. The ID is random for each Project object: numbering
restarts with every object, and CST drops the previous history entry when the
next one has the same title, which would lose that step on the next rebuild.

Transform configuration and execution retain their existing caching policy.
The shared project cache keeps commands from all wrappers in insertion order.
A normal Transform execution or a recorded Solid command drains
that cache into one history entry. Finish a Transform's settings and execution
before starting a different operation. Queuing incomplete configuration and then
calling a Solid execution includes that configuration in the Solid entry.

If CST rejects a flushed entry, py4cst drops its commands and raises the error. They used to stay
queued, so every later entry repeated them and failed too. Send the whole sequence again, starting
with `reset()`.

For deliberate batching, pass `flush_cache=None` to public execution methods such as
`brick.create(flush_cache=None)` and `solid.perform_add_operation(a, b, flush_cache=None)`,
then finish with `project.generate_history_list_from_cache('Batch name')`.
Native-name `cache_method` calls remain supported. Generated execution methods
still flush by default unless overridden on that call. Cached setters default
to `flush_cache=None` and can force a shared-cache flush with a string title. See the
[flush override details](wrapper_history_audit.md#per-call-flush-overrides).

Direct calls (`invoke_method`), direct Solid methods below, and all queries run
immediately against the live model. They neither execute nor flush pending cache
items. They can therefore overtake queued commands. When they depend on queued
work, explicitly flush that work first. This preserves intentional manual batches;
there is no new implicit flush or synchronization barrier. A query before that
explicit flush reads the pre-batch model. `record_method` also creates a separate
immediate entry; it does not drain the cache. This existing boundary is tested.

`set_save_history(False)` on a wrapper makes its cache/record calls execute
directly, in call order, and makes its automatic flush a no-op. Flush any pending
recorded batch before switching modes or mixing direct and recorded wrappers.
Changing the flag does not migrate, discard, or execute already queued commands.
For a completely unrecorded build, set the flag on every participating wrapper.

Existing positional arguments and return values are unchanged. Cached methods
now also accept a keyword-only flush_cache argument with a mapping-derived default.
The explicit `record_history = false` exceptions now stay direct even when a
caller enables the Solid history flag. To deliberately record one of those
commands with its replayable setup, use `cache_method` and an explicit flush.
Ordinary Solid and Transform calls now create history and can take longer due to
CST recording. Explicitly disabling history restores direct execution.

## Audit

Every method present in the two mappings is listed below, including both
ChamferEdge overloads. Neither mapping contains queries or return-value commands.
Cached means queued only when the wrapper's history flag is enabled. Bypass
means the generated method explicitly dispatches directly, even with that flag on.
Previously every Solid method effectively bypassed history; every Transform
method also did so because its constructor disabled history.

Named Solid mutations Delete, Rename, ChangeComponent, ChangeMaterial and
MergeMaterialsOfComponent have explicit operands and join the four Booleans in
history. SplitShape is also recorded: the CST reference confirms it separates
disconnected parts using the named solid and component, without cutting picks.
BlendEdge, both ChamferEdge overloads, the face operations, ShellAdvanced, ThickenSheetAdvanced,
SliceShape, FillupSpaceAdvanced, AttachActiveWCS, the individual colors and the mesh and simulation
settings of a solid used to stay direct. They changed the model, but the next history rebuild lost
the change without an error. They are recorded now. Pick, WCS and Component commands are recorded
too, so the picks and the working plane they need are replayed before them.
`test_solid_changes_survive_rebuild` compares the solids before and after a full rebuild in CST.

Only FastModelUpdate, ShapeVisualizationAccuracy2 and ShapeVisualizationOffset remain direct. They
set how CST updates and displays a model, not the model.
Transform picked-point, selection and touch settings retain the existing cache
policy; replay still requires picks/state to be included by the caller.

### Solid

| Python | VBA | Kind | Cached | Auto flush | Bypass |
| --- | --- | --- | --- | --- | --- |
| `delete` | `Delete` | mutation | yes | Solid: Delete | no |
| `rename` | `Rename` | mutation | yes | Solid: Rename | no |
| `change_component` | `ChangeComponent` | mutation | yes | Solid: ChangeComponent | no |
| `change_material` | `ChangeMaterial` | mutation | yes | Solid: ChangeMaterial | no |
| `set_use_individual_color` | `SetUseIndividualColor` | mutation | yes | Solid: SetUseIndividualColor | no |
| `change_individual_color` | `ChangeIndividualColor` | mutation | yes | Solid: ChangeIndividualColor | no |
| `set_fast_model_update` | `FastModelUpdate` | display/session/mesh setting | no | - | yes |
| `perform_add_operation` | `Add` | mutation | yes | Solid: Add | no |
| `perform_insert_operation` | `Insert` | mutation | yes | Solid: Insert | no |
| `perform_intersect_operation` | `Intersect` | mutation | yes | Solid: Intersect | no |
| `perform_subtract_operation` | `Subtract` | mutation | yes | Solid: Subtract | no |
| `merge_materials_of_component` | `MergeMaterialsOfComponent` | mutation | yes | Solid: MergeMaterialsOfComponent | no |
| `set_shape_visualization_accuracy2` | `ShapeVisualizationAccuracy2` | display/session/mesh setting | no | - | yes |
| `set_shape_visualization_offset` | `ShapeVisualizationOffset` | display/session/mesh setting | no | - | yes |
| `attach_active_wcs` | `AttachActiveWCS` | mutation | yes | Solid: AttachActiveWCS | no |
| `blend_edge` | `BlendEdge` | mutation | yes | Solid: BlendEdge | no |
| `chamfer_edge1_deg` | `ChamferEdge` | mutation | yes | Solid: ChamferEdge | no |
| `chamfer_edge2_deg` | `ChamferEdge` | mutation | yes | Solid: ChamferEdge | no |
| `slice_shape` | `SliceShape` | mutation | yes | Solid: SliceShape | no |
| `split_shape` | `SplitShape` | mutation | yes | Solid: SplitShape | no |
| `thicken_sheet_advanced` | `ThickenSheetAdvanced` | mutation | yes | Solid: ThickenSheetAdvanced | no |
| `shell_advanced` | `ShellAdvanced` | mutation | yes | Solid: ShellAdvanced | no |
| `fillup_space_advanced` | `FillupSpaceAdvanced` | mutation | yes | Solid: FillupSpaceAdvanced | no |
| `move_selected_face` | `MoveSelectedFace` | mutation | yes | Solid: MoveSelectedFace | no |
| `move_selected_planar_face` | `MoveSelectedPlanarFace` | mutation | yes | Solid: MoveSelectedPlanarFace | no |
| `offset_selected_faces` | `OffsetSelectedFaces` | mutation | yes | Solid: OffsetSelectedFaces | no |
| `remove_selected_faces` | `RemoveSelectedFaces` | mutation | yes | Solid: RemoveSelectedFaces | no |
| `set_selected_face_radius` | `SelectedFaceRadius` | mutation | yes | Solid: SelectedFaceRadius | no |
| `set_mesh_step_width` | `SetMeshStepWidth` | mutation | yes | Solid: SetMeshStepWidth | no |
| `set_mesh_extend_width` | `SetMeshExtendwidth` | mutation | yes | Solid: SetMeshExtendwidth | no |
| `set_automesh_fixpoints` | `SetAutomeshFixpoints` | mutation | yes | Solid: SetAutomeshFixpoints | no |
| `set_material_based_refinement` | `SetMaterialBasedRefinement` | mutation | yes | Solid: SetMaterialBasedRefinement | no |
| `set_mesh_properties` | `SetMeshProperties` | mutation | yes | Solid: SetMeshProperties | no |
| `set_use_for_simulation` | `SetUseForSimulation` | mutation | yes | Solid: SetUseForSimulation | no |
| `set_use_thin_sheet_mesh_for_shape` | `SetUseThinSheetMeshForShape` | mutation | yes | Solid: SetUseThinSheetMeshForShape | no |
| `set_mesh_refinement` | `SetMeshRefinement` | mutation | yes | Solid: SetMeshRefinement | no |

### Transform

| Python | VBA | Kind | Cached | Auto flush | Bypass |
| --- | --- | --- | --- | --- | --- |
| `reset` | `Reset` | configuration | yes | - | no |
| `set_name` | `Name` | configuration | yes | - | no |
| `add_name` | `AddName` | configuration | yes | - | no |
| `translate_curve` | `TranslateCurve` | execution (selection possible) | yes | Transform: TranslateCurve | no |
| `scale_curve` | `ScaleCurve` | execution (selection possible) | yes | Transform: ScaleCurve | no |
| `rotate_curve` | `RotateCurve` | execution (selection possible) | yes | Transform: RotateCurve | no |
| `mirror_curve` | `MirrorCurve` | execution (selection possible) | yes | Transform: MirrorCurve | no |
| `translate_wire` | `TranslateWire` | execution (selection possible) | yes | Transform: TranslateWire | no |
| `scale_wire` | `ScaleWire` | execution (selection possible) | yes | Transform: ScaleWire | no |
| `rotate_wire` | `RotateWire` | execution (selection possible) | yes | Transform: RotateWire | no |
| `mirror_wire` | `MirrorWire` | execution (selection possible) | yes | Transform: MirrorWire | no |
| `translate_coil` | `TranslateCoil` | execution (selection possible) | yes | Transform: TranslateCoil | no |
| `scale_coil` | `ScaleCoil` | execution (selection possible) | yes | Transform: ScaleCoil | no |
| `rotate_coil` | `RotateCoil` | execution (selection possible) | yes | Transform: RotateCoil | no |
| `mirror_coil` | `MirrorCoil` | execution (selection possible) | yes | Transform: MirrorCoil | no |
| `transform` | `Transform` | execution (selection possible) | yes | Transform | no |
| `set_use_picked_points` | `UsePickedPoints` | configuration | yes | - | no |
| `set_invert_picked_points` | `InvertPickedPoints` | configuration | yes | - | no |
| `set_multiple_objects` | `MultipleObjects` | configuration | yes | - | no |
| `set_group_objects` | `GroupObjects` | configuration | yes | - | no |
| `set_origin` | `Origin` | configuration | yes | - | no |
| `set_center` | `Center` | configuration | yes | - | no |
| `set_vector` | `Vector` | configuration | yes | - | no |
| `set_scale_factor` | `ScaleFactor` | configuration | yes | - | no |
| `set_angle` | `Angle` | configuration | yes | - | no |
| `set_plane_normal` | `PlaneNormal` | configuration | yes | - | no |
| `set_matrix` | `Matrix` | configuration | yes | - | no |
| `set_number_of_repetitions` | `Repetitions` | configuration | yes | - | no |
| `set_component` | `Component` | configuration | yes | - | no |
| `set_material` | `Material` | configuration | yes | - | no |
| `set_multiple_selection` | `MultipleSelection` | configuration | yes | - | no |
| `set_destination` | `Destination` | configuration | yes | - | no |
| `set_auto_destination` | `AutoDestination` | configuration | yes | - | no |
| `set_touch` | `Touch` | configuration | yes | - | no |
| `add_name_to_active_touch_set` | `AddNameToActiveTouchSet` | configuration | yes | - | no |
| `add_name_to_passive_touch_set` | `AddNameToPassiveTouchSet` | configuration | yes | - | no |
| `set_touch_tolerance` | `TouchTolerance` | configuration | yes | - | no |
| `set_touch_max_num_iterations` | `TouchMaxIterations` | configuration | yes | - | no |
| `set_touch_heuristic` | `TouchHeuristic` | configuration | yes | - | no |
| `set_touch_offset` | `TouchOffset` | configuration | yes | - | no |

## Automated checks

Run `python -m unittest discover -s tests -v` from the repository root.
The tests use a recording provider, real generated wrappers and the actual history
serializer. The Menger test checks the 20-position mask and interleaved commands,
not CAD geometry, generated copy names, volume, or a geometric union.
Wrappers are gitignored. The unit suite generates both classes in memory, so it
also works before local wrapper generation. To regenerate installed wrappers, run
`python tools/generate_vba_wrappers.py vba_mappings src/py4cst/cst/wrappers`
(the command replaces generated Python files in that directory).
There was no existing automated suite: `src/test.py` is just an import.

## Manual CST verification (required for geometric acceptance)

Use a licensed CST installation with a supported Python interpreter. Work in new,
throwaway Microwave Studio projects. Do not reuse a user's active model.

1. Create two overlapping named PEC bricks through history (using ordinary
   Brick.create() calls, whose history is now enabled by default). Use unit
   cubes with x ranges [0,1] and [0.5,1.5], both y,z ranges [0,1].
2. In four separate fresh projects call Add, Subtract, Intersect, and Insert via
   their existing `perform_*_operation` methods. Check operation-specific History
   List entries and their unchanged native arguments. Measure resulting volumes,
   shape names and bounds. Add should yield volume 1.5, Subtract 0.5 and Intersect
   0.5; check Insert's partition and retained bodies according to CST semantics.
3. Record a source cube, then call Transform reset, name, vector (2,0,0),
   multiple_objects(True), repetitions(1), and transform('Shape','Translate').
   Verify both the original cube and the translated copy, with x bounds [0,1]
   and [2,3]. Rotate an asymmetric brick 90 degrees around a specified free
   origin and axis; verify the bounds and volume. Inspect preceding setters in
   each Transform entry. Repeat curve/wire/coil Translate/Rotate/Scale/Mirror
   using suitable objects and inspect each operation's history.
4. Interleave complete Transform executions and Solid Booleans; inspect history
   order. Repeat using only cache_method native calls and one project flush:
   confirm exactly one entry with all commands in order. Flush before a query
   that must see those commands. Repeat a build with every participating wrapper
   set_save_history(False); compare live geometry and confirm no new entries.
5. Check Delete, Rename, ChangeComponent, ChangeMaterial, SplitShape and
   MergeMaterialsOfComponent with explicit names. For each selection-dependent
   exception in the audit, confirm the ordinary call still executes immediately
   and adds no history. Do not expect that unrecorded change to survive a rebuild.
6. Menger smoke: create a unit seed cube at (0,0,0). Make copies at the other 19
   offsets (x,y,z) in {0,1,2} cubed for which at most one coordinate equals 1.
   Use fresh source copies before any union; take actual generated copy names
   from CST rather than assuming a naming suffix. Unite the 20 cells into a
   level-one solid. Repeat with level-one copies at offsets (3x,3y,3z) to obtain
   level two, uniting intermediate levels through Solid.Add. Expected volumes
   are 20 and 400, and bounds are [0,3] and [0,9] on each axis.
7. For each recorded build, capture body count, names, materials, components,
   per-body volume, bounds and (for the sponge) topology/void locations. Call
   project.get_modeler().full_history_rebuild(), then compare those measurements
   within CAD tolerance. Save, close and reopen the file and repeat. Inspect the
   native CST messages for errors even if Python returned without an exception.

CST geometric execution and replay equivalence are separate from the command
regressions and must not be inferred from their passing status.

## Validation environment

The non-CST suite ran on Python 3.14.3. CST 2024's extension rejects that Python
version; the opt-in integration suite uses the installed Python 3.9 instead. Run
`tests/test_cst_geometry_integration.py -v` with `PY4CST_RUN_CST=1` under a
CST-supported interpreter after generating wrappers. The test opens and closes
its own session and new projects; it does not attach to the active user project.

The installed CST 2024 Solid Object reference was consulted for explicit-name
SplitShape semantics, cutting-plane/pick dependencies, GetVolume,
GetNameOfShapeFromIndex, and IsPointInsideShape. The follow-up audit enables history by default across the mapping collection
and documents explicit runtime/display exceptions separately.

### Executed results (2026-11-11)

- The initial Solid/Transform revision passed nine non-CST tests on Python 3.14.3.
- The initial revision passed five integration tests in CST 2024 using Python 3.9:
  Booleans with full rebuild; source-preserving translation with copy placement;
  rotation and manual batching with rebuild; direct geometry execution; and a
  two-level Menger sponge. Measured sponge volumes were 20 and 400 before and
  after rebuild, with one final body, a retained corner and a central void.
- Add/Subtract/Intersect volumes matched 1.5/0.5/0.5. Insert's target volume
  remained positive and unchanged by rebuild; complete partition verification
  across all retained bodies remains manual.
- `git diff --check` passed. Generated Solid and Transform wrappers were refreshed
  locally; this repository intentionally excludes generated wrappers from git.

Remaining manual checks include visual History List inspection, all-body Insert
partition comparison, non-Boolean Solid replay, selection-dependent exceptions,
curve/wire/coil operations, detailed bounds/topology comparison and save/reopen
persistence. Passing volume and sampled-point tests does not establish complete
geometric equivalence for arbitrary models.
