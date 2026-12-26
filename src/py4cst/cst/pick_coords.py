from typing import Optional
import warnings


def get_pick_coords(coords: Optional[tuple]) -> tuple:
    """Returns the reference coordinates that CST stores together with a pick.

    CST creates the element from the pick, but opens a saved project with these coordinates. If
    both points have the same ones, it reports that the length must not be zero.
    """
    if coords is None:
        warnings.warn(
            'No coordinates given for the pick. CST may fail to open the saved project. Pass the '
            'coordinates of the picked point or edge.', stacklevel=3)
        return 0, 0, 0
    x, y, z = coords
    return x, y, z
