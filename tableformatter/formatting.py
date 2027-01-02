"""Value formatting: the bundled formatters, type formatters, and the rule for what a cell shows."""
from __future__ import annotations

import decimal
import enum
import numbers
import re
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from wcwidth import wcswidth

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


class ColumnFormatter:
    """A formatter that looks at its whole column before formatting any of it.

    Write `for_column(values)`: it is called once per column with the values about to be formatted there (all
    rows, or the first `sample` rows), and returns the function that formats each one. Nothing is remembered
    on the formatter itself, so one object can serve many columns and tables. Where a column's values have
    nothing in common (a transposed table, a single object drawn as fields and values, a cell's own formatter)
    each value is given alone.

    Any callable object with a `for_column` method is treated this way; this class only saves writing __call__.
    """

    def for_column(self, values: Sequence[Any]) -> Callable[[Any], str]:
        raise NotImplementedError

    def __call__(self, value: Any) -> str:
        return self.for_column([value])(value)


class AlignDecimal(ColumnFormatter):
    """Pads numbers with spaces so that their decimal points line up. No digit is changed.

    Whole numbers come out right-justified. Numbers it cannot place (1e-07, nan) are right-justified too; None
    is blank; text that is not a number is returned as it is.
    """

    _PLACED = re.compile(r"([-+]?[\d,_]*)((?:\.\d*)?%?)")

    def for_column(self, values: Sequence[Any]) -> Callable[[Any], str]:
        split = self._split
        before = after = loose = 0
        for value in values:
            if type(value) is int:
                if value >= 0:  # whole numbers are the common case: only their length matters
                    digits = 1 if value < 10 else 2 if value < 100 else len(str(value))
                    if digits > before:
                        before = digits
                    continue
            parts = split(value)
            if parts is not None:
                whole, rest = parts
                if rest is None:
                    loose = max(loose, _width(whole))
                else:
                    before, after = max(before, _width(whole)), max(after, _width(rest))
        width = max(before + after, loose)
        tail = ' ' * after

        def aligned(value: Any) -> str:
            kind = type(value)
            if kind is int:  # the common cases, kept short
                return str(value).rjust(before) + tail
            if kind is float:
                text = repr(value)
                point = text.find('.')
                if point >= 0 and 'e' not in text:
                    return ' ' * (before - point) + text + ' ' * (after - len(text) + point)
            parts = split(value)
            if parts is None:
                return '' if value is None or value is MISSING else str(value)
            whole, rest = parts
            if rest is None:
                return ' ' * (width - _width(whole)) + whole
            return ' ' * (before - _width(whole)) + whole + rest + ' ' * (after - _width(rest))

        return aligned

    @classmethod
    def _split(cls, value: Any) -> tuple[str, str | None] | None:
        """(digits before the point, the rest) of a number; (text, None) for a number that has no place
        (1e-07, nan); None for anything that is not a number."""
        kind = type(value)
        if kind is int:
            return str(value), ''
        if kind is float:
            text = repr(value)
            if 'e' in text or 'n' in text:  # 1e-07, nan, inf
                return text, None
            whole, _, fraction = text.partition('.')
            return whole, '.' + fraction
        if isinstance(value, str):
            text = value.strip()
            if not text or not (text[0].isdigit() or text[0] in '+-.'):
                return None
        elif isinstance(value, (int, float, decimal.Decimal, numbers.Real)) and not isinstance(value, bool):
            text = str(value)  # numbers.Real takes in numpy's numbers, which are not ints or floats
        else:
            return None
        match = cls._PLACED.fullmatch(text)
        if match and any(map(str.isdigit, text)):
            return match.group(1), match.group(2)
        return (text, None) if _is_float(text) else None


def _width(text: str) -> int:
    """How many character cells the text takes on screen: digits written full-width take two each."""
    if text.isascii():
        return len(text)
    width = wcswidth(text)
    return width if width >= 0 else len(text)


def _is_float(text: str) -> bool:
    try:
        float(text)
    except ValueError:
        return False
    return True


_ALIGN_DECIMAL = AlignDecimal()
_TYPE_FORMATTERS: dict[type, Callable[[Any], str]] = {}
# Built in, and tried last. Tables drawn for 0.1.x-style calls with columns skip these (Table.default_formatters).
_DEFAULT_FORMATTERS: dict[type, Callable[[Any], str]] = {
    enum.Enum: lambda member: member.name, int: _ALIGN_DECIMAL, float: _ALIGN_DECIMAL, decimal.Decimal: _ALIGN_DECIMAL}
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
    if defaults and kind is not bool and not issubclass(kind, enum.Enum) and issubclass(kind, numbers.Real):
        return _DEFAULT_FORMATTERS.get(float)  # numpy's numbers are numbers too, though not ints or floats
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
        # column -> formatter id -> the formatter its for_column() returned for that column
        self._bound: dict[Column, dict[int, Callable[[Any], str]]] = {}

    @property
    def text_is_plain(self) -> bool:
        """True when no formatter is registered for str: text is drawn as it is."""
        return self._for_str is None

    def pads(self, column: Column) -> bool:
        """True when a formatter made for this column alone formats it (after prepare()). Such a formatter may
        pad its values to line them up, so where the column is too narrow the padding is what must give way."""
        return column in self._bound

    def prepare(self, rows: Sequence[Any]) -> None:
        """Give every formatter that has `for_column` the values it is about to format in each column."""
        table = self.table
        candidates = [*table.formatters.values(), *_TYPE_FORMATTERS.values(),
                      *(_DEFAULT_FORMATTERS.values() if table.default_formatters else ())]
        by_type = any(hasattr(formatter, 'for_column') for formatter in candidates)
        for column in table.columns:
            own = column.formatter
            if (own is not None and not hasattr(own, 'for_column')) or (own is None and not by_type):
                continue
            groups: dict[int, tuple[Any, list[Any]]] = {}
            # Where the values of each type go: the list for their formatter, or None when it wants no list.
            lists: dict[type, list[Any] | None] = {type(MISSING): None}
            own_values: list[Any] = []
            for row in rows:
                cell = row.cells.get(column)
                if cell is None:
                    cell = row.cell(column)
                if cell.formatter is not None:
                    continue
                value = cell.value
                if own is not None:
                    if value is not MISSING:
                        own_values.append(value)
                    continue
                kind = type(value)
                values = lists.get(kind, _UNSET)
                if values is _UNSET:
                    formatter = self._by_type.get(kind, _UNSET)
                    if formatter is _UNSET:
                        formatter = self._by_type[kind] = find_formatter(kind, self._maps, table.default_formatters)
                    aware = formatter is not None and hasattr(formatter, 'for_column')
                    values = lists[kind] = groups.setdefault(id(formatter), (formatter, []))[1] if aware else None
                if values is not None:
                    values.append(value)
            if own_values:
                groups[id(own)] = (own, own_values)
            if groups:
                bound = self._bound[column] = {}
                for formatter, values in groups.values():
                    bound[id(formatter)] = _alone(formatter) if table.fields_in_rows else formatter.for_column(values)

    def resolve(self, column: Column, cell: Cell) -> str | Table:
        """The cell's text, or a Table when the value is to be drawn nested."""
        value = cell.value
        if value is MISSING:
            return ''
        formatter = cell.formatter
        if formatter is not None:
            return formatter(value)
        formatter = column.formatter
        if formatter is not None:
            if self._bound:
                bound = self._bound.get(column)
                if bound is not None:
                    return bound.get(id(formatter), formatter)(value)
            return formatter(value)
        kind = type(value)
        if kind is str:
            formatter = self._for_str
            if formatter is None:
                return value
            if self._bound:
                bound = self._bound.get(column)
                if bound is not None:
                    return bound.get(id(formatter), formatter)(value)
            return formatter(value)
        formatter = self._by_type.get(kind, _UNSET)
        if formatter is _UNSET:
            formatter = self._by_type[kind] = find_formatter(kind, self._maps, self.table.default_formatters)
        if formatter is not None:
            if self._bound:
                bound = self._bound.get(column)
                if bound is not None:
                    return bound.get(id(formatter), formatter)(value)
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


def _alone(formatter: Any) -> Callable[[Any], str]:
    """A column-aware formatter applied to each value by itself."""
    return lambda value: formatter.for_column([value])(value)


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
