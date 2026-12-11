"""tableformatter: turn Python data structures into formatted tables."""
import importlib.metadata

from . import _legacy
from ._legacy import (
    ANSI_ESCAPE_RE,
    ELLIPSIS,
    TAB_WIDTH,
    AlternatingRowGrid,
    Column,
    ColumnAlignment,
    FancyGrid,
    FormatBytes,
    FormatCommas,
    Grid,
    Row,
    SparseGrid,
    TableColors,
    TableFormatter,
    WrapMode,
    generate_table,
    set_default_grid,
)
from ._legacy import _pad_columns as _pad_columns
from ._legacy import _printable_width as _printable_width
from ._legacy import _TableTextWrapper as _TableTextWrapper
from ._legacy import _text_wrap as _text_wrap
from ._legacy import _translate_tabs as _translate_tabs
from ._legacy import _wcswidth as _wcswidth

__version__ = importlib.metadata.version("tableformatter")

__all__ = [
    "ANSI_ESCAPE_RE",
    "DEFAULT_GRID",
    "ELLIPSIS",
    "TAB_WIDTH",
    "AlternatingRowGrid",
    "Column",
    "ColumnAlignment",
    "FancyGrid",
    "FormatBytes",
    "FormatCommas",
    "Grid",
    "Row",
    "SparseGrid",
    "TableColors",
    "TableFormatter",
    "WrapMode",
    "generate_table",
    "set_default_grid",
]


def __getattr__(name: str):
    # DEFAULT_GRID is rebound by set_default_grid(), so it is looked up on every access.
    if name == "DEFAULT_GRID":
        return _legacy.DEFAULT_GRID
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
