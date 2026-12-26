"""The tableformatter table model.

A Table holds raw values plus display options. It produces no strings itself: a renderer does that.
"""
from __future__ import annotations

import copy
import enum
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Final, Protocol

if TYPE_CHECKING:
    from .render.base import Renderer


class ColumnAlignment(enum.Enum):
    """Column alignment"""
    AlignLeft = 0
    AlignCenter = 1
    AlignRight = 2
    AlignTop = 10
    AlignBottom = 12

    def format_string(self):
        """Return the format string for this alignment"""
        if self == ColumnAlignment.AlignLeft:
            return '<'
        elif self == ColumnAlignment.AlignCenter:
            return '^'
        elif self == ColumnAlignment.AlignRight:
            return '>'
        elif self in (ColumnAlignment.AlignTop, ColumnAlignment.AlignBottom):
            return ''
        else:
            raise Exception('Invalid enumeration value')


class WrapMode(enum.Enum):
    """Cell wrap mode"""
    WRAP = 0
    """Wraps the cell contents"""
    WRAP_WITH_INDENT = 1
    """Wraps the cell contents and indents the wrapped lines with string defined in the column's wrap prefix"""
    TRUNCATE_END = 2
    """Truncates the end of the line with an ellipsis to indicate truncation"""
    TRUNCATE_FRONT = 3
    """Truncates the beginning of the line with an ellipsis to indicate truncation"""
    TRUNCATE_MIDDLE = 4
    """Truncates the middle of the line with an ellipsis to indicate truncation"""
    TRUNCATE_HARD = 5
    """Truncates the end of the line with no truncation indicator"""


class _Missing:
    """Marks a value the row item does not have. Renders as an empty cell."""

    _instance: _Missing | None = None

    def __new__(cls) -> _Missing:
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __bool__(self) -> bool:
        return False

    def __repr__(self) -> str:
        return "MISSING"


MISSING: Final = _Missing()


class Accessor(Protocol):
    """Gets one column's value out of a row item.

    Accessors must be hashable and compare by value: inference merges the columns found on different rows by
    their accessors.
    """

    def get(self, item: Any) -> Any:
        """Return the value, or MISSING when the item has none."""
        ...


@dataclass(frozen=True)
class IndexAccessor:
    """Value at a position (or key) of a subscriptable row item."""

    index: int

    def get(self, item: Any) -> Any:
        if isinstance(item, (str, bytes, bytearray, Mapping)):
            return MISSING  # strings are values, not rows of characters; positions are not mapping keys
        try:
            return item[self.index]
        except (IndexError, KeyError, TypeError):
            return MISSING


@dataclass(frozen=True)
class NameAccessor:
    """Value of a named key (for mappings) or attribute (for anything else).

    A mapping's keys win over its own methods, and mapping values are never called. A callable attribute is
    called with no arguments, so a named method gives its result: the user asked for it by name.
    AttributeError, even from inside a property, means the value is missing; other exceptions propagate.
    """

    name: str

    def get(self, item: Any) -> Any:
        if isinstance(item, Mapping):
            return item[self.name] if self.name in item else MISSING
        try:
            value = getattr(item, self.name)
        except AttributeError:
            return MISSING
        return value() if callable(value) else value


@dataclass(frozen=True)
class CallableAccessor:
    """Value computed from the whole row item. Exceptions propagate."""

    func: Callable[[Any], Any]

    def get(self, item: Any) -> Any:
        return self.func(item)


@dataclass(kw_only=True)
class Style:
    """Display options. A field left as None inherits from the next level out."""

    max_width: int | None = None
    """Maximum display width of a column's content. 0 means unlimited."""
    min_width: int | None = None
    padding: int | None = None
    wrap_mode: WrapMode | None = None
    wrap_prefix: str | None = None
    header_halign: ColumnAlignment | None = None
    header_valign: ColumnAlignment | None = None
    cell_halign: ColumnAlignment | None = None
    cell_valign: ColumnAlignment | None = None
    text_color: str | None = None
    """Escape sequence written before the text. '' means no colour."""

    @classmethod
    def merge(cls, *layers: Style) -> Style:
        """Combine layers, from least to most specific: later non-None fields win."""
        values: dict[str, Any] = {}
        for layer in layers:
            values.update({name: value for name, value in vars(layer).items() if value is not None})
        return cls(**values)

    def is_empty(self) -> bool:
        """True when every field is None, so this style changes nothing."""
        return vars(self) == _EMPTY_STYLE_VARS


_EMPTY_STYLE_VARS: Final = dict(vars(Style()))

DEFAULT_STYLE: Final = Style(
    max_width=0,
    min_width=0,
    padding=1,
    wrap_mode=WrapMode.WRAP,
    wrap_prefix=" » ",
    header_halign=ColumnAlignment.AlignLeft,
    header_valign=ColumnAlignment.AlignBottom,
    cell_halign=ColumnAlignment.AlignLeft,
    cell_valign=ColumnAlignment.AlignTop,
    text_color="",
)


class Column:
    """A column: its header, how to get its value from a row item, and how to show it.

    The positional arguments are those of the 0.1.x tf.Column(). Display options given here are stored in
    `style`; `attrib` and `obj_formatter` say where the value comes from and are turned into an accessor when
    the column is bound to data, unless `accessor` is given.
    """

    def __init__(self,
                 header: str | None = None,
                 width: int | None = None,
                 attrib: str | None = None,
                 wrap_mode: WrapMode | None = None,
                 wrap_prefix: str | None = None,
                 cell_padding: int | None = None,
                 header_halign: ColumnAlignment | None = None,
                 header_valign: ColumnAlignment | None = None,
                 cell_halign: ColumnAlignment | None = None,
                 cell_valign: ColumnAlignment | None = None,
                 formatter: Callable[[Any], str] | None = None,
                 obj_formatter: Callable[[Any], Any] | None = None,
                 *,
                 accessor: Accessor | None = None,
                 style: Style | None = None,
                 min_width: int | None = None) -> None:
        self.header = header
        """None means the column has no meaningful header (for example a tuple position)."""
        self.accessor = accessor
        self.formatter = formatter
        """Receives the cell value and returns its text."""
        self.attrib = attrib
        """Name of the key or attribute the value comes from."""
        self.obj_formatter = obj_formatter
        """Receives the whole row item and returns the value."""
        self.style = style if style is not None else Style()
        given = {"max_width": width, "min_width": min_width, "padding": cell_padding, "wrap_mode": wrap_mode,
                 "wrap_prefix": wrap_prefix, "header_halign": header_halign, "header_valign": header_valign,
                 "cell_halign": cell_halign, "cell_valign": cell_valign}
        for name, value in given.items():
            if value is not None:
                setattr(self.style, name, value)

    def copy(self) -> Column:
        """A copy with its own style, so changing one never changes the other."""
        duplicate = copy.copy(self)
        duplicate.style = copy.copy(self.style)
        return duplicate

    def __repr__(self) -> str:
        return f"Column({self.header!r}, accessor={self.accessor!r})"


class Cell:
    """One value plus optional per-cell overrides: a style and a formatter.

    The style is created only when first used: most cells never have one, and a table can have millions of cells.
    """

    __slots__ = ("_style", "formatter", "value")

    def __init__(self, value: Any = MISSING, style: Style | None = None,
                 formatter: Callable[[Any], str] | None = None) -> None:
        self.value = value
        self._style = style
        self.formatter = formatter
        """Formats this cell instead of the column's formatter (set on the cells of a transposed table)."""

    @property
    def style(self) -> Style:
        if self._style is None:
            self._style = Style()
        return self._style

    @style.setter
    def style(self, style: Style) -> None:
        self._style = style

    def has_style(self) -> bool:
        """True when the cell overrides anything, without creating a style."""
        return self._style is not None and not self._style.is_empty()

    def __repr__(self) -> str:
        return f"Cell({self.value!r}, style={self._style!r})"


class Row:
    """A row: the original item, its cells, and display options.

    Row(1, 2, 3, text_color=...) is the 0.1.x way to give one row of data its own options; several values make
    a tuple item, a single value is the item itself. Use Row.of(item) to wrap an item directly.
    """

    def __init__(self, *values: Any, text_color: str | None = None, style: Style | None = None) -> None:
        self.values = values
        """The values as given to the constructor."""
        self.item: Any = values[0] if len(values) == 1 else values
        """The original row item the cells are taken from."""
        self.cells: dict[Column, Cell] = {}
        """Cells keyed by their Column object, so dropping, reordering or adding columns keeps values in place."""
        self.style = style if style is not None else Style()
        if text_color is not None:
            self.style.text_color = text_color

    @classmethod
    def of(cls, item: Any, cells: dict[Column, Cell] | None = None, style: Style | None = None) -> Row:
        """A row for one item, whatever its type."""
        row = cls.__new__(cls)
        row.values = (item,)
        row.item = item
        row.cells = cells if cells is not None else {}
        row.style = style if style is not None else Style()
        return row

    def cell(self, column: Column) -> Cell:
        """This row's cell for a column. A column added after ingest gets its value from its accessor."""
        found = self.cells.get(column)
        if found is None:
            value = column.accessor.get(self.item) if column.accessor is not None else MISSING
            found = self.cells[column] = Cell(value)
        return found

    def __repr__(self) -> str:
        return f"Row({self.item!r})"


@dataclass(eq=False)
class Table:
    columns: list[Column]
    rows: list[Row]
    style: Style = field(default_factory=Style)
    show_header: bool | None = None
    """None means: show it when any column has a header."""
    row_header: bool = False
    """The first column is drawn as a header column."""

    def header_visible(self) -> bool:
        if self.show_header is not None:
            return self.show_header
        return any(column.header is not None for column in self.columns)

    def resolve_style(self, column_index: int, row_index: int | None = None) -> Style:
        """Effective style for a column, or for one cell when row_index is given.

        Precedence, most specific first: cell, row, column, table, defaults.
        """
        column = self.columns[column_index]
        resolved = Style.merge(DEFAULT_STYLE, self.style, column.style)
        if row_index is None:
            return resolved
        return cell_style(resolved, self.rows[row_index], column)

    def transpose(self) -> Table:
        """A new table in which the columns are shown as rows and the rows as columns.

        Options travel with the data they were set on. Each original column becomes a row carrying that column's
        style and formatter; each original row becomes a column carrying that row's style. With a visible
        header, the headers become a first column drawn as a header column. If this table has `row_header`, its
        first column becomes the header row of the result. This table is not changed.
        """
        from .formatting import cell_text  # formatting imports this module

        header_visible = self.header_visible()
        sources = list(self.columns)
        heading_source = sources.pop(0) if self.row_header and sources else None

        new_columns: list[Column] = []
        header_column = None
        if header_visible:
            corner = heading_source.header if heading_source is not None else None
            header_column = Column(corner)
            new_columns.append(header_column)
        data_columns = []
        for row in self.rows:
            heading = cell_text(heading_source, row.cell(heading_source)) if heading_source is not None else None
            column = Column(heading, style=copy.copy(row.style))
            data_columns.append(column)
            new_columns.append(column)

        new_rows = []
        for source in sources:
            cells: dict[Column, Cell] = {}
            if header_column is not None:
                pinned = Style(cell_halign=ColumnAlignment.AlignRight, cell_valign=ColumnAlignment.AlignTop)
                cells[header_column] = Cell(source.header or '', pinned, formatter=_header_text)
            for row, column in zip(self.rows, data_columns, strict=True):
                original = row.cell(source)
                style = copy.copy(original._style) if original.has_style() else None
                cells[column] = Cell(original.value, style, original.formatter or source.formatter)
            new_rows.append(Row.of(source, cells, copy.copy(source.style)))

        return Table(columns=new_columns, rows=new_rows, style=copy.copy(self.style),
                     show_header=heading_source is not None, row_header=header_visible)

    def render(self, renderer: Renderer | None = None) -> str:
        if renderer is None:
            from .render.builtin import BuiltinRenderer

            renderer = BuiltinRenderer()
        return renderer.render(self)


def cell_style(column_style: Style, row: Row, column: Column) -> Style:
    """One cell's effective style, given its column's already-resolved style.

    Most cells have no row or cell overrides, so they share the column's style object instead of merging again.
    """
    return _cell_style(column_style, row, column, row.style.is_empty())


def _cell_style(column_style: Style, row: Row, column: Column, row_style_empty: bool) -> Style:
    cell = row.cell(column)
    if row_style_empty and not cell.has_style():
        return column_style
    return Style.merge(column_style, row.style, cell.style)


def row_cell_styles(column_styles: list[Style], row: Row, columns: list[Column],
                    row_merges: dict[tuple, list[Style]] | None = None) -> list[Style]:
    """cell_style() for every cell of a row, checking the row's own style only once.

    row_merges caches column styles merged with a row style, keyed by the row style's values, so that many rows
    with equal styles (say, the same text colour) merge with each column once rather than once per cell. Pass the
    same dict for every row of one table.
    """
    if row.style.is_empty():
        return [_cell_style(style, row, column, True) for style, column in zip(column_styles, columns, strict=True)]
    key = tuple(vars(row.style).values())
    merged = row_merges.get(key) if row_merges is not None else None
    if merged is None:
        merged = [Style.merge(style, row.style) for style in column_styles]
        if row_merges is not None:
            row_merges[key] = merged
    styles = []
    for style, column in zip(merged, columns, strict=True):
        cell = row.cell(column)
        styles.append(Style.merge(style, cell.style) if cell.has_style() else style)
    return styles


def _header_text(value: Any) -> str:
    """Formatter for the header cells of a transposed table: the header text as it is."""
    return value
