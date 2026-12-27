# Welcome to py4cst!

This is a small python library that provides wrappers for CST Studio Suite python library as well as some useful high level tools to setup your projects and to read out the results.

py4cst is under active development, and its API may still change between versions. Contributions are welcome!

## Installation

```
pip install py4cst
```

To run the library directly from a clone of the repository without installing it, generate the VBA wrappers first (requires Python 3.11 or newer, or `tomli`):

```
python tools/generate_vba_wrappers.py vba_mappings src/py4cst/cst/wrappers
```

## Update 0.5.1

- `Monitor.set_subvolume` now sends its corners in the order CST expects. Before, the monitor recorded a wrong box or no result. If your script swaps the numbers to get around this, pass the lowest and the highest corner instead.
- The descriptions of `Monitor` and `FarfieldPlot` now explain two pitfalls of CST:
  - On fine meshes, the time domain solver can give far too low efficiencies and too high directivities, because it measures the radiated power too close to the model. Give the farfield monitor a larger box with `set_use_subvolume(True)` and `set_subvolume()`.
  - `FarfieldPlot.get_max_value`, `get_min_value` and `get_mean_value` use only the current plot, which is one polar cut after `reset()`. Choose the 3D plot for the whole pattern.

## Update 0.5.0

Scripts written for 0.4.0 work without changes. The [release notes](https://github.com/JustArri/py4cst/blob/v0.5.0/docs/release_notes_0.5.0.md) have examples and known limits.

- New curves: `EdgeCurve` copies picked edges, `LoftCurves` connects closed curves into a surface or a solid, and `HelicalCurve` creates helices (only CST 2027, use `AnalyticalCurve` in CST 2024).
- `STEP` imports and exports solids. CST ignores the unit of the file unless you call both `set_version()` and `set_scale_to_unit()`.
- `Touchstone` exports S-, Y- and Z-parameters.
- `Solid.create_shape_from_faces` copies picked faces into a sheet, and `TraceFromCurve.set_delete_curve(False)` keeps the curve.
- Only in CST 2027: `Solid.do_these_geometrically_intersect`, `Solid.merge_solids_with_same_material_name` and `Wire.does_exist`.

## Update 0.4.0

Support for CST Studio Suite 2027 next to 2024, many fixes, and new curves, solid queries, picks and solver settings. Some existing scripts need changes, and some results can change because CST now gets settings that were lost before. Read the [release notes](https://github.com/JustArri/py4cst/blob/v0.4.0/docs/release_notes_0.4.0.md) before you update. The main changes for existing scripts:

- `Modeler.report_vba` and the other `Modeler.report_*` methods are gone. Use `Project.query_vba`, `query_function` or `query_method`.
- `set_pick_as_point1` and `set_pick_as_point2` of ports and lumped elements take the coordinates of the pick. Without them, CST may fail to open the saved project.
- `ResultModule.ItemFilter.ZERO_D_ONE_D` replaces `ZERO_D` and `ONE_D`.
- Several methods take other arguments, for example `Mesh.set_surface_smoothing` and the mesh settings of `Wire`.

## Update 0.3.3

- Installing from GitHub or from a clone of the repository now includes the VBA wrappers (`py4cst.cst.wrappers`), which were missing before.

## Update 0.3.2

Improved farfield plots:

- `FarFieldPlotter(style="cst")` draws the farfield in the look of CST Studio Suite. The default look is still the same.
- `FarFieldPlotter` and `ffplot` no longer show thin mesh lines between the faces, which were visible mainly in PDF files.

## Update 0.3.1

Bug fixes in the farfield plots and image export:

- `FarFieldPlotter` and `ffplot` now color the farfield by its field value. Older versions colored it by height, so plots made with them should be exported again.
- `Project.export_image_to_file` and `Project.export_image_to_clipboard` now work. They bring their project to the front in CST.

## Update 0.3.0

Bug fixes in the VBA wrappers, farfield utilities, result readers and history list. Changes that can affect existing scripts:

- The `py4cst.CST` package is now `py4cst.cst`; update your imports, e.g. `from py4cst.cst import Project`.
- History list titles end with an ID that is unique to each `Project` object, e.g. `Create Brick:0 [3f9a1c]`.
- Double quotes in text arguments are escaped automatically; do not double them yourself.
- `MeshAdaption3D`: the methods for `Add1DResultStopCriterion` and `EnableLinearGrowthLimitation` are now `add_1d_result_stop_criterion` and `set_enable_linear_growth_limitation`.
- `Project.lock(False)` now unlocks the project.

## Update 0.2.0

Added VBA mappings. VBA wrappers are now generated automatically from TOML files, including documentation.

# Usage

Check the *examples* directory.

## Choosing the CST version

By default, py4cst uses the newest installed CST Studio Suite that supports your Python version. For example, CST 2024 supports Python up to 3.11 and CST 2027 supports Python 3.10 to 3.14. To use a specific version, pass its year or its installation directory:

```python
ifc = Interface(2024)
ifc = Interface(r'C:\Program Files\CST Studio Suite 2027')
```

CST reads only results that were saved by the same or the previous version. For example, CST 2027 can't read results from a project saved with CST 2024. `Results` therefore uses the installed version that fits the project, if it supports your Python version. Otherwise, open and save the project with the newer CST version first.

A Python process can use only one CST version. To work with two versions, use a separate process for each.

## Geometry history

See [geometry history policy and CST verification](docs/geometry_history.md) for
Solid/Transform recording defaults, manual batching, direct-call ordering, and replay checks.

History recording is enabled by default for generated model wrappers, including
Brick and Material. Ordinary `create()` calls record their queued configuration.
See the [complete wrapper audit](docs/wrapper_history_audit.md) for runtime/display
exceptions, regeneration instructions, and compatibility details.

Generated methods accept a keyword-only `flush_cache: Optional[str]` override, with defaults from their
mappings. For example, use `brick.create(flush_cache=None)` to queue creation and
`project.generate_history_list_from_cache("Batch")` to execute the batch together.

Generated methods also accept keyword-only `cache`, defaulting to the mapping.
For example, `component.create("cell", cache=True, flush_cache=None)` queues an
ordinarily immediate command. Queries and explicitly direct methods reject
`cache=True`; `save_history=False` remains the way to disable recording.
