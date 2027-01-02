"""tableformatter: turn Python data structures into formatted tables."""
import importlib.metadata

from .colors import Palette, TableColors
from .compat import TableFormatter, generate_table
from .describe import Col, clear_cache, column
from .formatting import (
    AlignDecimal,
    ColumnFormatter,
    FormatBytes,
    FormatCommas,
    register_formatter,
    unregister_formatter,
)
from .ingest import ingest, register_handler, register_inspector, unregister_handler, unregister_inspector
from .model import (
    MISSING,
    Accessor,
    AttrAccessor,
    CallableAccessor,
    Cell,
    ChainAccessor,
    Column,
    ColumnAlignment,
    IndexAccessor,
    ItemAccessor,
    KeyAccessor,
    NameAccessor,
    Nesting,
    Row,
    Style,
    Table,
    WrapMode,
)
from .render.builtin import BuiltinRenderer, grids
from .render.builtin.grids import AlternatingRowGrid, FancyGrid, Grid, InnerGrid, SparseGrid, set_default_grid
from .render.builtin.text import ANSI_ESCAPE_RE, ELLIPSIS, TAB_WIDTH

# 0.1.x private names that existing code and tests import.
from .render.builtin.text import TableTextWrapper as _TableTextWrapper
from .render.builtin.text import ansi_wcswidth as _wcswidth
from .render.builtin.text import display_width as _printable_width
from .render.builtin.text import pad_to_width as _pad_columns
from .render.builtin.text import text_wrap as _text_wrap
from .render.builtin.text import translate_tabs as _translate_tabs
from .stream import stream

__version__ = importlib.metadata.version("tableformatter")

__all__ = [
    "ANSI_ESCAPE_RE",
    "DEFAULT_GRID",
    "ELLIPSIS",
    "MISSING",
    "TAB_WIDTH",
    "Accessor",
    "AlignDecimal",
    "AlternatingRowGrid",
    "AttrAccessor",
    "BuiltinRenderer",
    "CallableAccessor",
    "Cell",
    "ChainAccessor",
    "Col",
    "Column",
    "ColumnAlignment",
    "ColumnFormatter",
    "FancyGrid",
    "FormatBytes",
    "FormatCommas",
    "Grid",
    "IndexAccessor",
    "InnerGrid",
    "ItemAccessor",
    "KeyAccessor",
    "NameAccessor",
    "Nesting",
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
    "clear_cache",
    "column",
    "generate_table",
    "ingest",
    "register_formatter",
    "register_handler",
    "register_inspector",
    "set_default_grid",
    "stream",
    "unregister_formatter",
    "unregister_handler",
    "unregister_inspector",
]


def __getattr__(name: str):
    # DEFAULT_GRID is rebound by set_default_grid(), so it is looked up on every access.
    if name == "DEFAULT_GRID":
        return grids.get_default_grid()
    if name in ("RichRenderer", "to_rich"):  # looked up only when asked for: Rich is an optional dependency
        from .render import rich as rich_renderer

        return getattr(rich_renderer, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
