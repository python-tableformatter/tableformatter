import importlib.metadata
import importlib.resources

import tableformatter as tf


def test_version_comes_from_package_metadata():
    assert tf.__version__ == importlib.metadata.version("tableformatter")


def test_default_grid_attribute_tracks_set_default_grid():
    old = tf.DEFAULT_GRID
    grid = tf.SparseGrid()
    try:
        tf.set_default_grid(grid)
        assert tf.DEFAULT_GRID is grid
    finally:
        tf.set_default_grid(old)


def test_py_typed_ships_in_package():
    assert importlib.resources.files("tableformatter").joinpath("py.typed").is_file()
