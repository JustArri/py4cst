import unittest

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

from py4cst import ffplot


class FfplotColorTests(unittest.TestCase):
    def setUp(self):
        self.theta = np.linspace(0, 180, 37)
        self.phi = np.arange(0, 360, 5.0)
        self.figure = ffplot.new_figure()
        self.addCleanup(plt.close, "all")

    def surface(self):
        surfaces = [
            c for c in self.figure.axes[0].collections if isinstance(c, Poly3DCollection)]
        self.assertEqual(len(surfaces), 1)
        return surfaces[0]

    def face_values(self):
        shape = (len(self.theta) - 1, len(self.phi))
        return np.asarray(self.surface().get_array()).reshape(shape)

    def test_colors_follow_field_and_not_height(self):
        # Strongest at the horizon, where z = 0
        field = np.sin(np.deg2rad(self.theta))[:, None] * np.ones(len(self.phi))
        ffplot.plot_farfield_lin(field, self.theta, self.phi)
        faces = self.face_values()
        np.testing.assert_allclose(faces[:, 0], (field[:-1, 0] + field[1:, 0]) / 2)
        self.assertIn(int(faces[:, 0].argmax()), (17, 18))

    def test_colors_follow_phi(self):
        field = np.ones((len(self.theta), 1)) * (2 + np.cos(np.deg2rad(self.phi)))
        ffplot.plot_farfield_lin(field, self.theta, self.phi)
        closed = np.append(field[0], field[0, 0])
        np.testing.assert_allclose(self.face_values()[5], (closed[:-1] + closed[1:]) / 2)

    def test_color_scale_matches_colorbar(self):
        field = 10 * np.sin(np.deg2rad(self.theta))[:, None] * np.ones(len(self.phi))
        ffplot.plot_farfield_log(field, self.theta, self.phi, dyn_range=40.0)
        np.testing.assert_allclose(self.surface().get_clim(), (-20.0, 20.0))
        np.testing.assert_allclose(self.figure.axes[-1].get_ylim(), (-20.0, 20.0))

    def test_edges_match_faces(self):
        # Uncovered seams between faces show up as mesh lines, mainly in PDF files
        field = (1.5 + np.sin(np.deg2rad(self.theta)))[:, None] * np.ones(len(self.phi))
        ffplot.plot_farfield_lin(field, self.theta, self.phi)
        surface = self.surface()
        surface.figure.canvas.draw()
        np.testing.assert_allclose(surface.get_edgecolor(), surface.get_facecolor())
        self.assertGreater(len(np.unique(surface.get_facecolor(), axis=0)), 10)
        self.assertGreater(surface.get_linewidth()[0], 0)


if __name__ == "__main__":
    unittest.main()
