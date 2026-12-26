import unittest

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from py4cst.ff_plotter import FarFieldPlotter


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


if __name__ == "__main__":
    unittest.main()
