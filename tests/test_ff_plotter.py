import unittest
import warnings

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from py4cst.ff_plotter import (
    CST_AMBIENT, CST_COLORMAP, CST_DIFFUSE, FarFieldPlotter, _ShadedSurface)


class FarFieldPlotterColorTests(unittest.TestCase):
    def setUp(self):
        self.theta = np.linspace(0, 180, 37)
        self.phi = np.arange(0, 360, 5.0)
        self.addCleanup(plt.close, "all")

    def face_values(self, surface):
        shape = (len(self.theta) - 1, len(self.phi))
        return np.asarray(surface.get_array()).reshape(shape)

    def test_colors_follow_field_and_not_height(self):
        # Strongest at the horizon, where z = 0
        field = np.sin(np.deg2rad(self.theta))[:, None] * np.ones(len(self.phi))
        surface = FarFieldPlotter().plot_linear(field, self.theta, self.phi)
        faces = self.face_values(surface)
        np.testing.assert_allclose(faces[:, 0], (field[:-1, 0] + field[1:, 0]) / 2)
        self.assertIn(int(faces[:, 0].argmax()), (17, 18))

    def test_colors_follow_phi(self):
        field = np.ones((len(self.theta), 1)) * (2 + np.cos(np.deg2rad(self.phi)))
        faces = self.face_values(FarFieldPlotter().plot_linear(field, self.theta, self.phi))
        closed = np.append(field[0], field[0, 0])
        np.testing.assert_allclose(faces[5], (closed[:-1] + closed[1:]) / 2)

    def test_color_scale_matches_colorbar(self):
        field = 10 * np.sin(np.deg2rad(self.theta))[:, None] * np.ones(len(self.phi))
        plotter = FarFieldPlotter()
        surface = plotter.plot_log(field, self.theta, self.phi, dyn_range=40.0)
        np.testing.assert_allclose(surface.get_clim(), (-20.0, 20.0))
        np.testing.assert_allclose(plotter.fig.axes[-1].get_ylim(), (-20.0, 20.0))

    def test_edges_match_faces(self):
        # Uncovered seams between faces show up as mesh lines, mainly in PDF files
        field = (1.5 + np.sin(np.deg2rad(self.theta)))[:, None] * np.ones(len(self.phi))
        surface = FarFieldPlotter().plot_linear(field, self.theta, self.phi)
        surface.figure.canvas.draw()
        np.testing.assert_allclose(surface.get_edgecolor(), surface.get_facecolor())
        self.assertGreater(len(np.unique(surface.get_facecolor(), axis=0)), 10)
        self.assertGreater(surface.get_linewidth()[0], 0)


class FarFieldPlotterCstStyleTests(unittest.TestCase):
    def setUp(self):
        self.theta = np.linspace(0, 180, 37)
        self.phi = np.arange(0, 360, 5.0)
        # Radiates only above a ground plane, as in the paper example
        pattern = np.where(self.theta <= 90, 10 * np.sin(np.deg2rad(self.theta)), 0)
        self.field = pattern[:, None] * np.ones(len(self.phi))
        self.addCleanup(plt.close, "all")

    def plot(self):
        plotter = FarFieldPlotter(style="cst")
        surface = plotter.plot_log(self.field, self.theta, self.phi, dyn_range=40.0)
        return plotter, surface

    def test_colormap_has_33_bands(self):
        self.assertEqual(CST_COLORMAP.N, 33)
        self.assertEqual(CST_COLORMAP(0.0), (0.0, 0.0, 1.0, 1.0))
        self.assertEqual(CST_COLORMAP(1.0), (1.0, 0.0, 0.0, 1.0))

    def test_colorbar_covers_dynamic_range_with_cst_ticks(self):
        plotter, _ = self.plot()
        plotter.fig.canvas.draw()
        colorbar = plotter.fig.axes[-1]
        np.testing.assert_allclose(colorbar.get_ylim(), (-20.0, 20.0))
        labels = [t.get_text().replace("\N{MINUS SIGN}", "-") for t in colorbar.get_yticklabels()]
        self.assertEqual(labels, ["-20", "-10.3", "-4.24", "1.82", "7.88", "13.9", "20"])

    def test_shading_at_known_normals(self):
        # Faces in the planes z = 0 and x = 0, and one with no area
        faces = np.array([
            [[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]],
            [[0, 0, 0], [0, 1, 0], [0, 1, 1], [0, 0, 1]],
            [[0, 0, 0]] * 4,
        ], dtype=float)
        surface = _ShadedSurface(faces, np.ones((3, 4)))
        full, none = CST_AMBIENT + CST_DIFFUSE, CST_AMBIENT
        for view, expected in (((90, 0), (full, none, none)), ((0, 180), (none, full, none))):
            colors = surface._get_shaded_colors(*view)
            for channel in range(3):
                np.testing.assert_allclose(colors[:, channel], expected, atol=1e-12)
            np.testing.assert_allclose(colors[:, 3], 1)

    def test_shading_follows_view(self):
        plotter, surface = self.plot()
        images = []
        for view in ((35, -160), (80, 20), (35, -160)):
            plotter.ax.view_init(*view)
            plotter.fig.canvas.draw()
            images.append(np.asarray(plotter.fig.canvas.buffer_rgba()).copy())
            np.testing.assert_allclose(
                np.sort(surface.get_facecolor(), axis=0),
                np.sort(surface._get_shaded_colors(*view), axis=0))
            np.testing.assert_allclose(surface.get_edgecolor(), surface.get_facecolor())
        np.testing.assert_array_equal(images[0], images[2])

    def test_degenerate_faces_cause_no_warnings(self):
        for field in (self.field, np.ones_like(self.field)):
            with self.subTest(maximum=field.max()), warnings.catch_warnings():
                warnings.simplefilter("error", RuntimeWarning)
                plotter = FarFieldPlotter(style="cst")
                surface = plotter.plot_log(field, self.theta, self.phi, dyn_range=40.0)
                plotter.fig.canvas.draw()
                self.assertTrue(np.isfinite(surface.get_facecolor()).all())

    def test_axis_limits_match_default_style(self):
        plotter, _ = self.plot()
        default = FarFieldPlotter()
        default.plot_log(self.field, self.theta, self.phi, dyn_range=40.0)
        for name in ("get_xlim", "get_ylim", "get_zlim"):
            np.testing.assert_allclose(
                getattr(plotter.ax, name)(), getattr(default.ax, name)(), rtol=0.05)

    def test_unknown_style_is_rejected(self):
        with self.assertRaises(ValueError):
            FarFieldPlotter(style="unknown")


if __name__ == "__main__":
    unittest.main()
