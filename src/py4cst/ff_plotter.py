from __future__ import annotations
from dataclasses import dataclass
from typing import Any
from matplotlib.axes import Axes
from matplotlib.cm import ScalarMappable
from matplotlib.figure import Figure
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
import matplotlib.colors as mcolors
import matplotlib.pyplot as plt
import numpy as np


DEFAULT_ZOOM = 1.2
DEFAULT_COLORMAP = "turbo"

# Color bands of the CST farfield plot, from the lowest to the highest value
CST_COLORMAP = mcolors.ListedColormap(
    [
        "#0000ff", "#001cff", "#003cff", "#005cff", "#007cff", "#009cff", "#00bcff",
        "#00dcff", "#00fcff", "#00ffee", "#00ffda", "#00ffc7", "#00ffb4", "#00ff89",
        "#00ff5c", "#00ff30", "#00ff03", "#2aff00", "#57ff00", "#84ff00", "#b0ff00",
        "#c5ff00", "#d8ff00", "#ebff00", "#feff00", "#ffe000", "#ffc000", "#ffa000",
        "#ff8000", "#ff6000", "#ff4000", "#ff2000", "#ff0000",
    ],
    name="cst_farfield",
)
# Shading of the CST farfield plot, fitted to an image exported from CST
CST_AMBIENT = 0.627
CST_DIFFUSE = 0.231

STYLES = ("default", "cst")


@dataclass
class PlotBounds:
    left: float
    right: float
    top: float
    bottom: float

    @classmethod
    def from_zoom(cls, zoom: float = DEFAULT_ZOOM) -> PlotBounds:
        margin = zoom - 1.0
        return cls(
            left=-margin,
            right=1.0 + margin,
            top=1.0 + margin,
            bottom=-margin,
        )


class _ShadedSurface(Poly3DCollection):
    """Surface lit from the camera. It is shaded again whenever the view changes."""

    def __init__(self, faces: np.ndarray, colors: np.ndarray, **kwargs: Any) -> None:
        self._base_colors = colors
        self._normals = self._get_unit_normals(faces)
        self._shaded_view = None
        super().__init__(faces, facecolors=colors, edgecolors=colors, **kwargs)

    def do_3d_projection(self) -> float:
        view = (self.axes.elev, self.axes.azim)
        if view != self._shaded_view:
            self._shaded_view = view
            colors = self._get_shaded_colors(*view)
            self.set_facecolor(colors)
            self.set_edgecolor(colors)
        return super().do_3d_projection()

    def _get_shaded_colors(self, elev_deg: float, azim_deg: float) -> np.ndarray:
        elev, azim = np.deg2rad(elev_deg), np.deg2rad(azim_deg)
        to_camera = np.array(
            [np.cos(elev) * np.cos(azim), np.cos(elev) * np.sin(azim), np.sin(elev)]
        )
        brightness = CST_AMBIENT + CST_DIFFUSE * np.abs(self._normals @ to_camera)
        colors = self._base_colors.copy()
        colors[:, :3] *= brightness[:, None]
        return colors

    @staticmethod
    def _get_unit_normals(faces: np.ndarray) -> np.ndarray:
        # The diagonals also work for faces with two identical corners (at the poles)
        normals = np.cross(faces[:, 2] - faces[:, 0], faces[:, 3] - faces[:, 1])
        lengths = np.linalg.norm(normals, axis=1, keepdims=True)
        # Faces with no area are invisible, their normals stay zero
        return np.divide(normals, lengths, out=np.zeros_like(normals), where=lengths > 0)


class FarFieldPlotter:
    """
    Plots farfields in 3D.

    The style "cst" imitates the farfield plot of CST Studio Suite: 33 flat color bands, shading
    by the view direction, thin reference circles and matching color bar ticks. The view can be
    changed at any time using ax.view_init().
    """

    def __init__(
        self,
        *,
        fig: Figure | None = None,
        ax: Axes | None = None,
        colormap: str | mcolors.Colormap | None = None,
        zoom: float = DEFAULT_ZOOM,
        style: str = "default",
    ) -> None:
        if style not in STYLES:
            raise ValueError(f"Unknown style '{style}', use one of {STYLES}.")

        self.fig, self.ax = self._resolve_figure_and_axes(fig, ax)
        self.style = style
        if colormap is None:
            colormap = CST_COLORMAP if style == "cst" else DEFAULT_COLORMAP
        self.colormap = colormap
        self.bounds = PlotBounds.from_zoom(zoom)

    @staticmethod
    def _resolve_figure_and_axes(
        fig: Figure | None,
        ax: Axes | None,
    ) -> tuple[Figure, Axes]:
        if ax is not None:
            ax_fig = ax.get_figure()

            if fig is not None and ax_fig is not fig:
                raise ValueError(
                    "The provided ax does not belong to the provided fig."
                )

            fig = ax_fig

        elif fig is not None:
            ax = fig.add_subplot(111, projection="3d")

        else:
            fig = plt.figure()
            ax = fig.add_subplot(111, projection="3d")

        if fig is None:
            raise RuntimeError("Could not determine figure from the supplied axes.")

        return fig, ax

    def set_bounding_box(
        self,
        *,
        left: float = 0.0,
        right: float = 1.0,
        top: float = 1.0,
        bottom: float = 0.0,
    ) -> None:
        self.bounds = PlotBounds(
            left=left,
            right=right,
            top=top,
            bottom=bottom,
        )

    def plot_linear(
        self,
        e_mag: np.ndarray,
        theta_deg: np.ndarray,
        phi_deg: np.ndarray,
        *,
        units: str | None = None,
        colormap: str | mcolors.Colormap | None = None,
    ) -> Any:
        e_mag = np.asarray(e_mag)
        theta_deg = np.asarray(theta_deg)
        phi_deg = np.asarray(phi_deg)
        e_mag, phi_deg = self._close_phi_seam(e_mag, phi_deg)
        radius = e_mag - np.min(e_mag)

        if self.style == "cst":
            self._draw_reference_circles(radius=1.0, linewidth=0.8)
        else:
            self._draw_reference_circles()
        self._draw_xyz_axes()

        return self._draw_surface(
            values=e_mag,
            theta_deg=theta_deg,
            phi_deg=phi_deg,
            radius=radius,
            units=units,
            colormap=colormap or self.colormap,
        )

    def plot_log(
        self,
        field: np.ndarray,
        theta_deg: np.ndarray,
        phi_deg: np.ndarray,
        dyn_range: float,
        *,
        units: str | None = None,
        colormap: str | mcolors.Colormap | None = None,
    ) -> Any:
        field_db = self._field_to_db(
            np.abs(field),
            dyn_range=dyn_range,
        )

        return self.plot_linear(
            field_db,
            theta_deg,
            phi_deg,
            units=units,
            colormap=colormap,
        )

    def show(self, **kwargs: Any) -> None:
        plt.show(**kwargs)

    def _draw_surface(
        self,
        *,
        values: np.ndarray,
        theta_deg: np.ndarray,
        phi_deg: np.ndarray,
        radius: np.ndarray,
        units: str | None,
        colormap: str | mcolors.Colormap,
    ) -> Any:
        phi_grid, theta_grid = np.meshgrid(phi_deg, theta_deg)

        theta_rad = np.deg2rad(theta_grid)
        phi_rad = np.deg2rad(phi_grid)

        radius_max = np.max(radius)
        if radius_max > 0:
            normalized_radius = radius / radius_max
        else:
            normalized_radius = np.zeros_like(radius)

        x, y, z = self._spherical_to_cartesian(
            theta_rad,
            phi_rad,
            normalized_radius,
        )

        face_values = (
            values[:-1, :-1] + values[1:, :-1] + values[:-1, 1:] + values[1:, 1:]
        ) / 4.0
        if self.style == "cst":
            surface = self._add_shaded_surface(x, y, z, values, face_values, colormap)
        else:
            surface = self._add_default_surface(x, y, z, values, face_values, colormap)

        self.ax.set_aspect("equal")
        self.ax.set_axis_off()
        self.ax.grid(False)

        self.fig.tight_layout()
        self.fig.subplots_adjust(
            left=self.bounds.left,
            right=self.bounds.right,
            top=self.bounds.top,
            bottom=self.bounds.bottom,
        )

        self._add_colorbar(
            values,
            colormap=colormap,
            units=units,
        )

        return surface

    def _add_default_surface(
        self,
        x: np.ndarray,
        y: np.ndarray,
        z: np.ndarray,
        values: np.ndarray,
        face_values: np.ndarray,
        colormap: str | mcolors.Colormap,
    ) -> Any:
        surface = self.ax.plot_surface(
            x,
            y,
            z,
            cmap=colormap,
            edgecolor="none",
            rstride=1,
            cstride=1,
            antialiased=True,
            linewidth=0,
            zorder=0.5,
        )

        # plot_surface colors faces by their z coordinate, use the field value instead
        surface.set_array(face_values.ravel())
        surface.set_clim(float(np.min(values)), float(np.max(values)))
        # Cover the seams between faces, which PDF viewers show as mesh lines
        surface.set_edgecolor("face")
        surface.set_linewidth(0.3)

        return surface

    def _add_shaded_surface(
        self,
        x: np.ndarray,
        y: np.ndarray,
        z: np.ndarray,
        values: np.ndarray,
        face_values: np.ndarray,
        colormap: str | mcolors.Colormap,
    ) -> Any:
        points = np.stack((x, y, z), axis=-1)
        faces = np.stack(
            (points[:-1, :-1], points[1:, :-1], points[1:, 1:], points[:-1, 1:]),
            axis=2,
        ).reshape(-1, 4, 3)

        norm = mcolors.Normalize(float(np.min(values)), float(np.max(values)))
        colors = plt.get_cmap(colormap, CST_COLORMAP.N)(norm(face_values.ravel()))
        surface = _ShadedSurface(faces, colors, linewidths=0.3, zorder=0.5)
        self.ax.add_collection3d(surface)
        self.ax.auto_scale_xyz(x, y, z, had_data=True)

        return surface

    def _add_colorbar(
        self,
        values: np.ndarray,
        *,
        colormap: str | mcolors.Colormap,
        units: str | None,
    ) -> None:
        value_min = float(np.min(values))
        value_max = float(np.max(values))

        if self.style == "cst":
            num_colors = CST_COLORMAP.N
            step = (value_max - value_min) / num_colors
            ticks = [value_min] + [value_max - k * step for k in range(25, -1, -5)]
            tick_format = "%.3g"
        else:
            num_colors = 10
            ticks = np.linspace(value_min, value_max, num_colors)
            tick_format = None

        cmap = plt.get_cmap(colormap, num_colors)
        norm = mcolors.Normalize(
            vmin=value_min,
            vmax=value_max,
        )

        mappable = ScalarMappable(
            cmap=cmap,
            norm=norm,
        )

        colorbar = self.fig.colorbar(
            mappable=mappable,
            ax=self.ax,
            ticks=ticks,
            format=tick_format,
            shrink=0.55,
            pad=0.0,
            anchor=(-1.0, 0.5),
        )

        if units is not None:
            colorbar.ax.set_title(units, y=1.02)

    def _draw_reference_circles(
        self,
        radius: float = 1.05,
        linewidth: float = 2.0,
    ) -> None:
        angles = np.linspace(0.0, 2.0 * np.pi, 360)

        a = radius * np.cos(angles)
        b = radius * np.sin(angles)
        zero = np.zeros_like(angles)

        self.ax.plot(a, b, zero, linewidth=linewidth, color="b", zorder=0)
        self.ax.plot(zero, a, b, linewidth=linewidth, color="r", zorder=0)
        self.ax.plot(b, zero, a, linewidth=linewidth, color="g", zorder=0)

    def _draw_xyz_axes(
        self,
        radius: float = 1.2,
    ) -> None:
        self.ax.plot(
            [0, radius],
            [0, 0],
            [0, 0],
            color="r",
            linewidth=1.5,
            zorder=0,
        )
        self.ax.plot(
            [0, 0],
            [0, radius],
            [0, 0],
            color="g",
            linewidth=1.5,
            zorder=0,
        )
        self.ax.plot(
            [0, 0],
            [0, 0],
            [0, radius],
            color="b",
            linewidth=1.5,
            zorder=0,
        )

        self.ax.text(
            1.1 * radius,
            0,
            0,
            "x",
            weight="bold",
            color="k",
        )
        self.ax.text(
            0,
            1.05 * radius,
            0,
            "y",
            weight="bold",
            color="k",
        )
        self.ax.text(
            0,
            0,
            1.05 * radius,
            "z",
            weight="bold",
            color="k",
        )

    @staticmethod
    def _close_phi_seam(
        values: np.ndarray,
        phi_deg: np.ndarray,
    ) -> tuple[np.ndarray, np.ndarray]:
        values_closed = np.concatenate(
            (values, values[:, :1]),
            axis=1,
        )

        phi_closed = np.concatenate(
            (phi_deg, [360.0]),
        )

        return values_closed, phi_closed

    @staticmethod
    def _spherical_to_cartesian(
        theta_rad: np.ndarray,
        phi_rad: np.ndarray,
        radius: np.ndarray,
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        x = radius * np.sin(theta_rad) * np.cos(phi_rad)
        y = radius * np.sin(theta_rad) * np.sin(phi_rad)
        z = radius * np.cos(theta_rad)

        return x, y, z

    @staticmethod
    def _field_to_db(
        field: np.ndarray,
        dyn_range: float,
        *,
        floor: float = 1e-7,
    ) -> np.ndarray:
        if dyn_range <= 0:
            raise ValueError("dyn_range must be greater than zero.")

        field = np.maximum(field, floor)
        field_db = 20.0 * np.log10(field)

        threshold = np.max(field_db) - dyn_range

        return np.maximum(field_db, threshold)
