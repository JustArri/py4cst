# py4cst 0.5.0

This version adds curves from edges, lofts between curves, helices, STEP import and export, and
Touchstone export.

Scripts written for 0.4.0 work without changes. If you update from 0.3.3 or older, read the
[release notes of 0.4.0](https://github.com/JustArri/py4cst/blob/v0.4.0/docs/release_notes_0.4.0.md)
first.

## New classes

### `STEP`

Imports and exports solids:

```python
from py4cst.cst.wrappers import STEP

step = STEP(project)
step.reset()
step.set_file_name(r'C:\models\part.stp')
step.set_export_attributes()      # Names and materials
step.write_all()

step.reset()
step.set_file_name(r'C:\models\part.stp')
step.set_version()                # Both lines are needed to convert the unit
step.set_scale_to_unit()
step.set_import_attributes()
step.read()
```

Without both `set_version()` and `set_scale_to_unit()`, CST ignores the unit of the file: 2 cm become
2 mm in a project in mm.

If you import several files with the same name into one project, give each import another number with
`set_id()`. `get_id()` returns a free one, but only in CST 2027.

### `Touchstone`

Exports S-, Y- or Z-parameters of a solved project:

```python
from py4cst.cst.wrappers import Touchstone

touchstone = Touchstone(project)
touchstone.reset()
touchstone.set_file_name(r'C:\results\filter')   # CST adds the extension, such as .s2p
touchstone.set_format(Touchstone.Format.REAL_IMAGINARY)
touchstone.write()
```

CST converts S-parameters to 50 ohms by default. `set_impedance()` changes this impedance.
`set_renormalize(False)` writes the S-parameters as they are, but the file still names the reference
impedance.

### Curves

- **`EdgeCurve`** copies all picked edges into one curve item. The solid stays unchanged.
- **`LoftCurves`** connects two or more closed curves. By default the result is a surface;
  `set_solid()` creates a solid. Use `set_minimize_twist()` to connect circles with rectangles.
- **`HelicalCurve`** creates helices along the x, y or z axis. It needs CST 2027. In CST 2024, use
  `AnalyticalCurve`.

## New methods

| Method | What it does | CST |
|---|---|---|
| `Solid.create_shape_from_faces` | copies picked faces into a new sheet | 2024 and 2027 |
| `TraceFromCurve.set_delete_curve(False)` | keeps the curve | 2024 and 2027 |
| `Solid.do_these_geometrically_intersect` | tells whether two solids overlap | only 2027 |
| `Solid.merge_solids_with_same_material_name` | merges all solids that share a material | only 2027 |
| `Wire.does_exist` | tells whether a wire exists | only 2027 |

## Known limits

- `EdgeCurve` has no method for CST's `AddEdge`, because CST ignores that command. Pick the edges
  instead, for example with `Pick.pick_edge_from_point()`.
- `LoftCurves` and `TraceFromCurve` delete their curves by default. Use `set_delete_curves(False)` or
  `set_delete_curve(False)` to keep them.
- After `BlendCurve` or `ChamferCurve` creates a corner, CST numbers the edges of that curve item
  again. For outlines with several corners, use separate lines.
- CST can crash if the corner point given to `BlendCurve` or `ChamferCurve` belongs to neither edge.
- Functions for PCB projects were not checked for this version.

## Tested with

CST Studio Suite 2024.5 with Python 3.9 and CST Studio Suite 2027.1 with Python 3.14.
