"""The tableformatter table model.

A Table holds raw values plus display options. It produces no strings itself: a renderer does that.
"""
from __future__ import annotations

import copy
import dataclasses
import datetime
import enum
import numbers
import sys
import types
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import PurePath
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


_SCALAR_TYPES: Final = (str, bytes, bytearray, numbers.Number, enum.Enum, datetime.date, datetime.time,
                        datetime.timedelta, PurePath, uuid.UUID, type(None), type, types.FunctionType,
                        types.BuiltinFunctionType, types.ModuleType)


def is_record(value: Any) -> bool:
    """True for an instance of a class with declared fields: dataclass, attrs, pydantic model or namedtuple."""
    kind = type(value)
    if isinstance(value, type):
        return False
    if dataclasses.is_dataclass(kind) or hasattr(kind, "__attrs_attrs__"):
        return True
    if isinstance(value, tuple):
        return hasattr(kind, "_fields")
    pydantic = sys.modules.get("pydantic")  # never import pydantic just to check
    return pydantic is not None and isinstance(value, pydantic.BaseModel)


def is_series(value: Any) -> bool:
    """Is this a pandas Series? False when pandas has not been imported: nothing here imports it."""
    pandas = sys.modules.get("pandas")
    return pandas is not None and isinstance(value, pandas.Series)


def is_scalar(value: Any) -> bool:
    """True for a value shown as one cell: text, numbers, dates, None... and anything with no fields to show."""
    if isinstance(value, _SCALAR_TYPES):
        return True
    if isinstance(value, (Mapping, Sequence)) or is_record(value):
        return False
    numpy = sys.modules.get("numpy")
    if numpy is not None and isinstance(value, numpy.ndarray):
        return value.ndim == 0  # a 0-d array holds one value
    if is_series(value):
        return False
    if numpy is not None and isinstance(value, numpy.generic):
        return True
    if hasattr(type(value), "__slots__"):
        return False
    attributes = getattr(value, "__dict__", None)
    if attributes is None:
        return True
    if attributes:
        return False
    # No instance attributes: a value, unless its class declares fields or properties (an exception is a value).
    from . import describe

    try:
        info = describe.class_info(type(value))
    except Exception:
        return True
    return not info.fields and not info.properties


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
        kind = type(item)
        if kind is tuple or kind is list:  # nearly every row read by position
            try:
                return item[self.index]
            except (IndexError, TypeError):  # past the end; or a key, which a list does not have
                return MISSING
        if isinstance(item, Mapping):
            return MISSING  # positions are not mapping keys
        if isinstance(item, (str, bytes, bytearray)):
            return item if self.index == 0 else MISSING  # a string is one value, not a row of characters
        try:
            return item[self.index]
        except (IndexError, KeyError):
            pass
        except TypeError:
            return item if self.index == 0 and is_scalar(item) else MISSING  # a plain value is a row of one
        if self.index == 0 and not isinstance(item, Sequence) and is_scalar(item):
            return item  # a numpy scalar can be subscripted, but holds one value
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
class KeyAccessor:
    """Value under a mapping key of any hashable type. Missing for rows that are not mappings."""

    key: Any

    def get(self, item: Any) -> Any:
        if isinstance(item, Mapping):
            return item[self.key] if self.key in item else MISSING
        if is_series(item) and self.key in item.index:
            return item[self.key]
        return MISSING


@dataclass(frozen=True)
class AttrAccessor:
    """A guessed column: the value of a mapping key or of an attribute, read without side effects.

    Nothing is ever called, a method of the row item counts as missing, and an exception while reading (a
    property that raises) is a missing value rather than an error.
    """

    name: str

    def get(self, item: Any) -> Any:
        if type(item) is dict:  # nearly every row read by key
            return item.get(self.name, MISSING)
        if isinstance(item, Mapping):
            return item[self.name] if self.name in item else MISSING
        if isinstance(item, _SCALAR_TYPES):
            return MISSING
        try:
            value = getattr(item, self.name)
        except Exception:
            return MISSING
        if callable(value) and getattr(value, "__self__", None) is item:
            return MISSING
        return value


@dataclass(frozen=True)
class ScalarAccessor:
    """The row item itself, when it is a scalar (see is_scalar). Missing for rows that have fields."""

    def get(self, item: Any) -> Any:
        return item if is_scalar(item) else MISSING


@dataclass(frozen=True)
class PositionAccessor(IndexAccessor):
    """A guessed positional column: as IndexAccessor, but a record (a namedtuple, say) is read by its field
    names only, so it does not appear a second time under the positions of plain tuples in the same table."""

    def get(self, item: Any) -> Any:
        if type(item) is tuple or type(item) is list:
            try:
                return item[self.index]
            except IndexError:
                return MISSING
        if is_record(item) or is_scalar(item):
            return MISSING  # records are read by field name and plain values have a column of their own
        return IndexAccessor.get(self, item)


@dataclass(frozen=True)
class ItemAccessor:
    """The row item itself, whatever it is (the value column of key/value rows)."""

    def get(self, item: Any) -> Any:
        return item


@dataclass(frozen=True)
class LabelAccessor:
    """A column given only by name: a key or attribute of mapping and object rows, a position of sequence rows."""

    name: str
    index: int
    names: tuple[str, ...] = ()
    """Every plain name given in the same call. A namedtuple row is read by name only when all of them are its
    fields; otherwise the names are taken as labels for its positions."""

    def get(self, item: Any) -> Any:
        if type(item) is dict:  # nearly every row read by key
            return item.get(self.name, MISSING)
        if isinstance(item, Mapping):
            return item[self.name] if self.name in item else MISSING
        if isinstance(item, _SCALAR_TYPES):
            return item if self.index == 0 else MISSING
        if isinstance(item, tuple):
            fields = getattr(item, "_fields", None)
            if fields and all(name in fields for name in self.names or (self.name,)):
                return getattr(item, self.name)
            return IndexAccessor(self.index).get(item)
        if is_series(item):
            return item[self.name] if self.name in item.index else MISSING
        if hasattr(item, "__getitem__") and not is_record(item):
            return IndexAccessor(self.index).get(item)  # a sequence: its methods and attributes are not fields
        value = AttrAccessor(self.name).get(item)
        if value is MISSING and is_marked_method(item, self.name):
            return getattr(item, self.name)()  # a method its class marked with @tfmt.column
        return value


COLUMN_MARK: Final = "__tableformatter_column__"


def is_marked_method(item: Any, name: str) -> bool:
    """Is this the name of a method the item's class marked as a column with @tfmt.column?"""
    member = getattr(type(item), name, None)
    return callable(member) and hasattr(member, COLUMN_MARK)


@dataclass(frozen=True)
class ChainAccessor:
    """The inner accessor applied to the outer accessor's value: a field of a nested value."""

    outer: Accessor
    inner: Accessor

    def get(self, item: Any) -> Any:
        value = self.outer.get(item)
        return MISSING if value is MISSING or value is None else self.inner.get(value)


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
    """Spaces on each side of a column's content. It belongs to the whole column: set it on a table or a column
    (on a row or a cell it has no effect)."""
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


class Nesting(enum.Enum):
    """How a cell whose value is itself a container or an object is shown."""
    STR = "str"
    """str() of the value."""
    FLATTEN = "flatten"
    """The value's own fields become columns of this table, named parent.child."""
    NESTED = "nested"
    """The value is drawn as a table inside the cell."""


class Column:
    """A column: its header, how to get its value from a row item, and how to show it.

    The positional arguments are those of the 0.1.x tfmt.Column(). Display options given here are stored in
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
                 min_width: int | None = None,
                 nesting: Nesting | str | None = None,
                 description: str | None = None) -> None:
        self.nesting = Nesting(nesting) if nesting is not None else None
        """How a value that is itself a container or an object is shown. None follows the table."""
        self.description = description
        """What the column means. Kept for tools and other renderers; not drawn in a grid."""
        self.header = header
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

    @property
    def header(self) -> str | None:
        """None means the column has no meaningful header (for example a tuple position). A header that is not
        text (a number, say) is kept as its text."""
        return self._header

    @header.setter
    def header(self, header: Any) -> None:
        self._header = header if header is None or isinstance(header, str) else str(header)

    def copy(self) -> Column:
        """A copy with its own style, so changing one never changes the other."""
        duplicate = copy.copy(self)
        duplicate.style = copy.copy(self.style)
        return duplicate

    def __repr__(self) -> str:
        parts = [repr(self.header)]
        if self.accessor is not None:
            parts.append(f"accessor={self.accessor!r}")
        elif self.obj_formatter is not None:
            parts.append(f"obj_formatter={_name_of(self.obj_formatter)}")
        elif self.attrib is not None:
            parts.append(f"attrib={self.attrib!r}")
        if self.formatter is not None:
            parts.append(f"formatter={_name_of(self.formatter)}")
        if self.nesting is not None:
            parts.append(f"nesting={self.nesting.value!r}")
        for name, value in vars(self.style).items():
            if value is not None:
                parts.append(f"{name}={value.name if isinstance(value, enum.Enum) else repr(value)}")
        return f"Column({', '.join(parts)})"


def _name_of(function: Any) -> str:
    return getattr(function, "__qualname__", None) or type(function).__qualname__


class Cell:
    """One value plus optional per-cell overrides: a style and a formatter.

    The style is created only when first used: most cells never have one, and a table can have millions of cells.
    """

    __slots__ = ("_style", "formatter", "nesting", "value")

    def __init__(self, value: Any = MISSING, style: Style | None = None,
                 formatter: Callable[[Any], str] | None = None, nesting: Nesting | None = None) -> None:
        self.value = value
        self._style = style
        self.formatter = formatter
        """Formats this cell instead of the column's formatter (set on the cells of a transposed table)."""
        self.nesting = nesting
        """Nesting mode for this cell instead of the column's (set on the cells of a transposed table)."""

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

    The style is created only when first used: most rows never have one, and a table can have millions of rows.
    """

    def __init__(self, *values: Any, text_color: str | None = None, style: Style | None = None) -> None:
        self._values: tuple | None = values
        self.item: Any = values[0] if len(values) == 1 else values
        """The original row item the cells are taken from."""
        self.cells: dict[Column, Cell] = {}
        """Cells keyed by their Column object, so dropping, reordering or adding columns keeps values in place."""
        self._style = style
        if text_color is not None:
            self.style.text_color = text_color

    @property
    def values(self) -> tuple:
        """The values as given to the constructor."""
        return self._values if self._values is not None else (self.item,)

    @values.setter
    def values(self, values: tuple) -> None:
        self._values = values

    @property
    def style(self) -> Style:
        if self._style is None:
            self._style = Style()
        return self._style

    @style.setter
    def style(self, style: Style) -> None:
        self._style = style

    def has_style(self) -> bool:
        """True when the row overrides anything, without creating a style."""
        return self._style is not None and not self._style.is_empty()

    @classmethod
    def of(cls, item: Any, cells: dict[Column, Cell] | None = None, style: Style | None = None) -> Row:
        """A row for one item, whatever its type."""
        row = cls.__new__(cls)
        row._values = None
        row.item = item
        row.cells = cells if cells is not None else {}
        row._style = style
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
    sample: int | None = None
    """Measure column widths on the first N rows only; later, wider cells wrap to the width found. None: all rows."""
    default_formatters: bool = True
    fields_in_rows: bool = False
    """Each row is a field and not a record (a transposed table, a single object drawn as fields and values), so
    the values in a column have nothing in common: formatters that look at a whole column get each value alone."""
    """Use the built-in type formatters (an Enum shows its name). Off for 0.1.x-style calls that give columns."""
    nesting_path: frozenset = field(default_factory=frozenset, repr=False, compare=False)
    """Identities of the values this table is nested inside, so a value that contains itself is drawn once."""
    max_table_width: int | None = None
    """The most characters a line of the drawn table may take; the widest columns are narrowed to fit. None: no limit."""
    formatters: dict[type, Callable[[Any], str]] = field(default_factory=dict)
    """Type formatters for this table: they apply to values of a type (or a subclass) in any column."""
    nesting_depth: int = 0
    """Draw nested mappings, objects and sequences of those as tables inside cells, down to this many levels."""
    options: Any = None
    """The ingest options the table was built with (used when a nested value is ingested later)."""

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
                # A heading keeps its own look: the column's width limits, wrap mode and colour are for the data.
                pinned = Style(cell_halign=ColumnAlignment.AlignRight, cell_valign=ColumnAlignment.AlignTop,
                               max_width=0, min_width=0, wrap_mode=WrapMode.WRAP, wrap_prefix='', text_color='')
                cells[header_column] = Cell(source.header or '', pinned, formatter=_header_text)
            for row, column in zip(self.rows, data_columns, strict=True):
                original = row.cell(source)
                style = copy.copy(original._style) if original.has_style() else None
                cells[column] = Cell(original.value, style, original.formatter or source.formatter,
                                     original.nesting or source.nesting)
            new_rows.append(Row.of(source, cells, copy.copy(source.style)))

        return Table(columns=new_columns, rows=new_rows, style=copy.copy(self.style),
                     show_header=heading_source is not None, row_header=header_visible,
                     max_table_width=self.max_table_width, formatters=self.formatters,
                     default_formatters=self.default_formatters, fields_in_rows=not self.fields_in_rows,
                     nesting_path=self.nesting_path,
                     nesting_depth=self.nesting_depth, options=self.options)

    def flatten(self, column: Column | str | int) -> list[Column]:
        """Replace a column by one column per field of its values, named parent.child. One level per call.

        The column is given as the Column itself, its header, or its position. Returns the new columns. Where
        some of the column's values are plain (a number among dicts, say), the first of them is a column with
        the original header that shows those. A column of scalars or sequences, or one a formatter applies to,
        is left as it is and returned alone.
        """
        from .ingest import IngestOptions, child_columns  # ingest imports this module

        if isinstance(column, int):
            column = self.columns[column]
        elif isinstance(column, str):
            found = next((candidate for candidate in self.columns if candidate.header == column), None)
            if found is None:
                raise ValueError(f"no column with the header {column!r}")
            column = found
        options = self.options if isinstance(self.options, IngestOptions) else IngestOptions()
        items = [row.item for row in self.rows]
        children = child_columns(column, items if options.sample is None else items[:options.sample],
                                 options.all_inspectors(), (self.formatters,))
        if not children:
            return [column]
        position = self.columns.index(column)
        self.columns[position:position + 1] = children
        return children

    def render(self, renderer: Renderer | None = None) -> str:
        if renderer is None:
            from .render.builtin import BuiltinRenderer

            renderer = BuiltinRenderer()
        return renderer.render(self)


def cell_style(column_style: Style, row: Row, column: Column) -> Style:
    """One cell's effective style, given its column's already-resolved style.

    Most cells have no row or cell overrides, so they share the column's style object instead of merging again.
    """
    return _cell_style(column_style, row, column, not row.has_style())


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
    if row._style is None or row._style.is_empty():
        cells = row.cells
        for column in columns:
            cell = cells.get(column)
            if cell is None:
                cell = row.cell(column)
            if cell._style is not None and cell.has_style():
                break
        else:
            return column_styles  # no cell differs from its column (the usual row): the very same list
        return [_cell_style(style, row, column, True) for style, column in zip(column_styles, columns, strict=True)]
    key = tuple(vars(row.style).values())
    merged = row_merges.get(key) if row_merges is not None else None
    if merged is None:
        merged = [Style.merge(style, row.style) for style in column_styles]
        if row_merges is not None:
            row_merges[key] = merged
    cells = row.cells
    for column in columns:
        cell = cells.get(column)
        if cell is None:
            cell = row.cell(column)
        if cell._style is not None and cell.has_style():
            break
    else:
        return merged  # no cell adds to the row's style: the list shared by every row with this style
    styles = []
    for style, column in zip(merged, columns, strict=True):
        cell = row.cell(column)
        styles.append(Style.merge(style, cell.style) if cell.has_style() else style)
    return styles


def _header_text(value: Any) -> str:
    """Formatter for the header cells of a transposed table: the header text as it is."""
    return value
