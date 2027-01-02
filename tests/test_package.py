import importlib.metadata
import importlib.resources

import tableformatter as tfmt


def test_version_comes_from_package_metadata():
    assert tfmt.__version__ == importlib.metadata.version("tableformatter")


def test_default_grid_attribute_tracks_set_default_grid():
    old = tfmt.DEFAULT_GRID
    grid = tfmt.SparseGrid()
    try:
        tfmt.set_default_grid(grid)
        assert tfmt.DEFAULT_GRID is grid
    finally:
        tfmt.set_default_grid(old)


def test_py_typed_ships_in_package():
    assert importlib.resources.files("tableformatter").joinpath("py.typed").is_file()
