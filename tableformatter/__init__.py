"""tableformatter: turn Python data structures into formatted tables."""
import importlib.metadata

from ._legacy import Column, Row, TableFormatter, generate_table
from .colors import Palette, TableColors
from .formatting import FormatBytes, FormatCommas
from .ingest import ingest
from .model import ColumnAlignment, Style, Table, WrapMode
from .render.builtin import BuiltinRenderer, grids
from .render.builtin.grids import AlternatingRowGrid, FancyGrid, Grid, SparseGrid, set_default_grid
from .render.builtin.text import ANSI_ESCAPE_RE, ELLIPSIS, TAB_WIDTH

# 0.1.x private names that existing code and tests import; kept until slice 5.
from .render.builtin.text import TableTextWrapper as _TableTextWrapper
from .render.builtin.text import ansi_wcswidth as _wcswidth
from .render.builtin.text import display_width as _printable_width
from .render.builtin.text import pad_to_width as _pad_columns
from .render.builtin.text import text_wrap as _text_wrap
from .render.builtin.text import translate_tabs as _translate_tabs

__version__ = importlib.metadata.version("tableformatter")

__all__ = [
    "ANSI_ESCAPE_RE",
    "DEFAULT_GRID",
    "ELLIPSIS",
    "TAB_WIDTH",
    "AlternatingRowGrid",
    "BuiltinRenderer",
    "Column",
    "ColumnAlignment",
    "FancyGrid",
    "FormatBytes",
    "FormatCommas",
    "Grid",
    "Palette",
    "Row",
    "SparseGrid",
    "Style",
    "Table",
    "TableColors",
    "TableFormatter",
    "WrapMode",
    "_TableTextWrapper",
    "_pad_columns",
    "_printable_width",
    "_text_wrap",
    "_translate_tabs",
    "_wcswidth",
    "generate_table",
    "ingest",
    "set_default_grid",
]


def __getattr__(name: str):
    # DEFAULT_GRID is rebound by set_default_grid(), so it is looked up on every access.
    if name == "DEFAULT_GRID":
        return grids.get_default_grid()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
