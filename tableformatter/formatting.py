"""Value formatting: the bundled formatters, type formatters, and the rule for what a cell shows."""
from __future__ import annotations

import enum
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from .model import MISSING, Cell, Column, Nesting, Table, is_record, is_scalar


class FormatBytes:
    """Formats a value in bytes into a human readable string"""
    KB = 1024
    MB = KB * 1024
    GB = MB * 1024
    TB = GB * 1024

    def __call__(self, byte_size: int):
        """
        Formats a value in bytes into a human readable string
        :param byte_size: size in bytes
        :return: human-readable string
        """
        if byte_size is None:
            return ''
        if not isinstance(byte_size, int):
            try:
                byte_size = int(byte_size)
            except ValueError:
                return ''

        decimal_format = '{:.02f}'
        if byte_size > FormatBytes.TB:
            out = decimal_format.format(byte_size / FormatBytes.TB) + " TB"
        elif byte_size > FormatBytes.GB:
            out = decimal_format.format(byte_size / FormatBytes.GB) + " GB"
        elif byte_size > FormatBytes.MB:
            out = decimal_format.format(byte_size / FormatBytes.MB) + " MB"
        elif byte_size > FormatBytes.KB:
            out = decimal_format.format(byte_size / FormatBytes.KB) + " KB"
        else:
            out = decimal_format.format(byte_size) + "  B"

        return out


class FormatCommas:
    """Formats a number with comma separators"""
    def __call__(self, number: int | str):
        if number is None:
            return ''
        if isinstance(number, str):
            number = int(number)
        return format(number, ',d')


_TYPE_FORMATTERS: dict[type, Callable[[Any], str]] = {}
# Built in, and tried last. Tables drawn for 0.1.x-style calls with columns skip these (Table.default_formatters).
_DEFAULT_FORMATTERS: dict[type, Callable[[Any], str]] = {enum.Enum: lambda member: member.name}
MAX_NESTING = 32
_UNSET: Any = object()


def register_formatter(kind: type, formatter: Callable[[Any], str]) -> None:
    """Format every value of a type (or of a subclass of it), in any column of any table.

    A column's own formatter still wins, and so does a type formatter set on a table (Table.formatters).
    """
    _TYPE_FORMATTERS[kind] = formatter


def unregister_formatter(kind: type) -> None:
    """Remove a formatter added with register_formatter. Raises KeyError if there is none for that type."""
    del _TYPE_FORMATTERS[kind]


def find_formatter(kind: type, table_formatters: Sequence[Mapping[type, Any]] = (),
                   defaults: bool = True) -> Callable[[Any], str] | None:
    """The type formatter for a type: a table's, then a registered one, then a built-in one (unless `defaults`
    is False); within each, the most specific class first.

    A formatter for a class also formats its subclasses, with two exceptions that would surprise: a bool is not
    formatted as an int, and an enum member is not formatted as the int or str it also is. Give those a formatter
    of their own (for bool, enum.Enum or the enum class).
    """
    if kind is bool:
        classes: tuple[type, ...] = (bool, object)
    elif issubclass(kind, enum.Enum):
        classes = (*(klass for klass in kind.__mro__ if issubclass(klass, enum.Enum)), object)
    else:
        classes = kind.__mro__
    for formatters in (*table_formatters, _TYPE_FORMATTERS, _DEFAULT_FORMATTERS if defaults else None):
        if formatters:
            for klass in classes:
                found = formatters.get(klass)
                if found is not None:
                    return found
    return None


def is_nestable(value: Any) -> bool:
    """Can this value be drawn as a table of its own? Mappings, objects with fields, and sequences of those."""
    if is_scalar(value):
        return False
    if isinstance(value, (list, tuple, set, frozenset)) and not is_record(value):
        return bool(value) and all(not is_scalar(element) for element in value)
    return True


class Resolver:
    """Works out what each cell of one table shows. The order, first that applies:

    1. the cell's or the column's formatter (called even for None);
    2. a type formatter of the table, then a global one;
    3. the column's nesting mode, or the table's nesting depth: the value as a table of its own;
    4. str(), with None blank.
    """

    def __init__(self, table: Table) -> None:
        self.table = table
        self._maps = (table.formatters,) if table.formatters else ()
        self._by_type: dict[type, Any] = {}
        self._for_str = find_formatter(str, self._maps, table.default_formatters)

    def resolve(self, column: Column, cell: Cell) -> str | Table:
        """The cell's text, or a Table when the value is to be drawn nested."""
        value = cell.value
        if value is MISSING:
            return ''
        formatter = cell.formatter or column.formatter
        if formatter is not None:
            return formatter(value)
        kind = type(value)
        if kind is str:
            return value if self._for_str is None else self._for_str(value)
        formatter = self._by_type.get(kind, _UNSET)
        if formatter is _UNSET:
            formatter = self._by_type[kind] = find_formatter(kind, self._maps, self.table.default_formatters)
        if formatter is not None:
            return formatter(value)
        if value is None:
            return ''
        nesting = cell.nesting or column.nesting
        if (nesting is Nesting.NESTED or (nesting is None and self.table.nesting_depth > 0)) and is_nestable(value):
            path = self.table.nesting_path
            if id(value) not in path and len(path) < MAX_NESTING:  # a value inside itself is text the second time
                return self._nested(value)
        return str(value)

    def _nested(self, value: Any) -> Table:
        from .ingest import IngestOptions, _ingest  # ingest imports this module's users

        table = self.table
        options = table.options if isinstance(table.options, IngestOptions) else IngestOptions()
        nested = _ingest(value, None, options)
        nested.formatters = table.formatters
        nested.default_formatters = table.default_formatters
        nested.nesting_path = table.nesting_path | {id(value)}
        nested.nesting_depth = max(table.nesting_depth - 1, 0)
        return nested


def cell_text(column: Column, cell: Cell) -> str:
    """The display text for one cell, before wrapping.

    A missing value is always blank. Otherwise the cell's formatter, or else the column's, decides, and it is
    called even for None (FormatBytes relies on that). Without a formatter, None is blank and anything else goes
    through str().
    """
    value = cell.value
    if value is MISSING:
        return ''
    formatter = cell.formatter or column.formatter
    if formatter is not None:
        return formatter(value)
    if value is None:
        return ''
    return value if isinstance(value, str) else str(value)
