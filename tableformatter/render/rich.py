"""Draw tables with Rich (https://github.com/Textualize/rich) instead of the built-in renderer.

Rich is optional: install it with `pip install tableformatter[rich]`. This module imports Rich, so import it
only when you want it:

    from tableformatter.render.rich import RichRenderer, to_rich

    print(table.render(RichRenderer()))          # a string
    console.print(to_rich(table))                # a rich.table.Table, through your own Console

What carries over from the table model: headers, horizontal and vertical alignment, maximum and minimum
widths, wrapping versus truncating, padding, row and cell text colours, ANSI colours inside cell text, nested
tables (as Rich tables), the row-header column (bold), a maximum table width, and every formatter. Values with a
__rich__ or __rich_repr__ method are handed to Rich as they are when no formatter applies to them.

What does not, because Rich has no equivalent: the built-in grid styles and custom Grid classes (use Rich's
`box` instead), the wrap indent prefix, truncating at the front or in the middle (the end is truncated),
`sample` (Rich measures every row), and padding per column (Rich pads every column alike, so the largest
padding is used for all).

A Rich table is as wide as the console it is printed on allows. RichRenderer applies the table's
max_table_width; with to_rich() the width is your Console's.
"""
from __future__ import annotations

import io
from typing import Any, Literal

from ..formatting import Resolver, find_formatter
from ..model import MISSING, ColumnAlignment, Style, Table, WrapMode, row_cell_styles
from .builtin.text import display_width, translate_tabs

try:
    import rich.box
    import rich.console
    import rich.pretty
    import rich.table
    import rich.text
except ImportError as error:  # pragma: no cover - exercised only without Rich
    raise ImportError("tableformatter.render.rich needs the Rich library: pip install tableformatter[rich]") from error

_UNLIMITED = 1_000_000  # a console this wide never narrows a table
_JUSTIFY: dict[ColumnAlignment | None, Literal["left", "center", "right"]] = {
    ColumnAlignment.AlignLeft: "left", ColumnAlignment.AlignCenter: "center", ColumnAlignment.AlignRight: "right"}
_VERTICAL: dict[ColumnAlignment | None, Literal["top", "middle", "bottom"]] = {
    ColumnAlignment.AlignTop: "top", ColumnAlignment.AlignCenter: "middle", ColumnAlignment.AlignBottom: "bottom"}
_TRUNCATING: dict[WrapMode | None, Literal["ellipsis", "crop"]] = {
    WrapMode.TRUNCATE_END: "ellipsis", WrapMode.TRUNCATE_FRONT: "ellipsis",
    WrapMode.TRUNCATE_MIDDLE: "ellipsis", WrapMode.TRUNCATE_HARD: "crop"}


def to_rich(table: Table, *, box: rich.box.Box | None = None, **options: Any) -> rich.table.Table:
    """A rich.table.Table showing this table. Extra keyword arguments go to rich.table.Table (title, caption...)."""
    if box is not None:
        options["box"] = box
    options.setdefault("show_header", table.header_visible())
    styles = [table.resolve_style(i) for i in range(len(table.columns))]
    if styles:
        options.setdefault("padding", (0, max(style.padding or 0 for style in styles)))
    drawn = rich.table.Table(**options)

    for index, (column, style) in enumerate(zip(table.columns, styles, strict=True)):
        truncating = _TRUNCATING.get(style.wrap_mode)
        drawn.add_column(
            rich.text.Text.from_ansi(column.header or "", justify=_JUSTIFY.get(style.header_halign, "left")),
            justify=_JUSTIFY.get(style.cell_halign, "left"),
            vertical=_VERTICAL.get(style.cell_valign, "top"),
            overflow=truncating or "fold",
            no_wrap=truncating is not None,
            max_width=style.max_width or None,
            min_width=style.min_width or None,
            style="bold" if index == 0 and table.row_header else None,
        )

    resolver = Resolver(table)
    resolver.prepare(table.rows)
    maps = (table.formatters,) if table.formatters else ()
    merges: dict[tuple, list[Style]] = {}
    for row in table.rows:
        cell_styles = row_cell_styles(styles, row, table.columns, merges)
        cells = [_cell(resolver, maps, column, row.cell(column), cell_style, column_style)
                 for column, cell_style, column_style in zip(table.columns, cell_styles, styles, strict=True)]
        drawn.add_row(*cells)
    return drawn


def _cell(resolver: Resolver, maps: tuple, column: Any, cell: Any, style: Style, column_style: Style) -> Any:
    value = cell.value
    if value is not MISSING and value is not None and cell.formatter is None and column.formatter is None \
            and find_formatter(type(value), maps, resolver.table.default_formatters) is None:
        if hasattr(value, "__rich__") or hasattr(value, "__rich_console__"):
            return value
        if hasattr(value, "__rich_repr__"):
            return rich.pretty.Pretty(value)
    shown = resolver.resolve(column, cell)
    if isinstance(shown, Table):
        return to_rich(shown, box=rich.box.SIMPLE_HEAD, show_edge=False)
    if style.max_width and resolver.pads(column) and display_width(shown) > style.max_width:
        shown = shown.strip()  # too narrow for what the column's formatter lined up: its padding gives way
    text = rich.text.Text.from_ansi((style.text_color or "") + translate_tabs(shown))  # Rich breaks lines at tabs
    if style.cell_halign is not column_style.cell_halign:
        text.justify = _JUSTIFY.get(style.cell_halign, "left")
    return text


class RichRenderer:
    """Renders a Table to a string with Rich.

    :param width: the most characters a line may take; the table's max_table_width when None, and with neither
        the table is as wide as its content
    :param box: a rich.box style for the lines (rich.box.ROUNDED, rich.box.SIMPLE...)
    :param color: keep colours and styles as ANSI escape codes in the result (False gives plain text)
    Other keyword arguments go to rich.table.Table.
    """

    def __init__(self, *, width: int | None = None, box: rich.box.Box | None = None, color: bool = False,
                 **table_options: Any) -> None:
        self.width = width
        self.box = box
        self.color = color
        self.table_options = table_options

    def render(self, table: Table) -> str:
        if not table.columns:
            return ""
        width = self.width or table.max_table_width or _UNLIMITED
        buffer = io.StringIO()
        console = rich.console.Console(file=buffer, width=width, force_terminal=self.color,
                                       color_system="standard" if self.color else None, legacy_windows=False)
        console.print(to_rich(table, box=self.box, **self.table_options))
        return buffer.getvalue()
