"""The tableformatter table model.

A Table holds raw values plus display options. It produces no strings itself: a renderer does that.
"""
from __future__ import annotations

import dataclasses
import enum
from collections.abc import Callable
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
    """Gets one column's value out of a row item."""

    def get(self, item: Any) -> Any:
        """Return the value, or MISSING when the item has none."""
        ...


@dataclass(frozen=True)
class IndexAccessor:
    """Value at a position (or key) of a subscriptable row item."""

    index: int

    def get(self, item: Any) -> Any:
        try:
            return item[self.index]
        except (IndexError, KeyError, TypeError):
            return MISSING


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
            for f in dataclasses.fields(layer):
                value = getattr(layer, f.name)
                if value is not None:
                    values[f.name] = value
        return cls(**values)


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


@dataclass(eq=False)
class Column:
    """A column: its header, how to get its value from a row item, and how to show it."""

    header: str | None = None
    """None means the column has no meaningful header (for example a tuple position)."""
    accessor: Accessor | None = None
    formatter: Callable[[Any], str] | None = None
    style: Style = field(default_factory=Style)


@dataclass(eq=False)
class Cell:
    value: Any = MISSING
    style: Style = field(default_factory=Style)


@dataclass(eq=False)
class Row:
    item: Any
    """The original row item the cells were taken from."""
    cells: list[Cell]
    style: Style = field(default_factory=Style)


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
        layers = [DEFAULT_STYLE, self.style, self.columns[column_index].style]
        if row_index is not None:
            row = self.rows[row_index]
            layers.append(row.style)
            if column_index < len(row.cells):
                layers.append(row.cells[column_index].style)
        return Style.merge(*layers)

    def render(self, renderer: Renderer | None = None) -> str:
        if renderer is None:
            from .render.builtin import BuiltinRenderer

            renderer = BuiltinRenderer()
        return renderer.render(self)
