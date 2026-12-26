"""0.1.x compatibility: turn 0.1.x arguments into a v2 Table that draws exactly what 0.1.x draws.

This reproduces 0.1.x's input handling (generate_table's preprocessing plus TableFormatter's entry parsing) on
the v2 model. generate_table() and TableFormatter run on it from slice 5. Its 0.1.x guessing (for example a list
of dicts shown as their keys) is replaced by the v2 rules in slice 6. Transposed tables arrive in slice 4.
"""
from __future__ import annotations

import itertools
import sys
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from .ingest import ingest
from .model import (
    MISSING,
    Column,
    ColumnAlignment,
    Style,
    Table,
)

COL_OPT_WIDTH = 'col.width'
COL_OPT_WRAP_MODE = 'col.wrap.mode'
COL_OPT_WRAP_INDENT_PREFIX = 'col.wrap.indent.prefix'
COL_OPT_FIELD_FORMATTER = 'col.field.formatter'
COL_OPT_OBJECT_FORMATTER = 'col.object.formatter'
COL_OPT_HEADER_HALIGN = 'col.header.align.horiz'
COL_OPT_HEADER_VALIGN = 'col.header.align.vert'
COL_OPT_CELL_HALIGN = 'col.cell.align.horiz'
COL_OPT_CELL_VALIGN = 'col.cell.align.vert'
COL_OPT_CELL_PADDING = 'col.cell.pad.width'
COL_OPT_ATTRIB_NAME = 'col.attrib.name'

ROW_OPT_TEXT_COLOR = 'row.color.fore'
ROW_OPT_TEXT_BACKGROUND = 'row.color.back'

# 0.1.x column option key -> Style field
_STYLE_OPTIONS = {
    COL_OPT_WIDTH: 'max_width',
    COL_OPT_CELL_PADDING: 'padding',
    COL_OPT_WRAP_MODE: 'wrap_mode',
    COL_OPT_WRAP_INDENT_PREFIX: 'wrap_prefix',
    COL_OPT_HEADER_HALIGN: 'header_halign',
    COL_OPT_HEADER_VALIGN: 'header_valign',
    COL_OPT_CELL_HALIGN: 'cell_halign',
    COL_OPT_CELL_VALIGN: 'cell_valign',
}


# 0.1.x read values differently from the v2 accessors. These reproduce it exactly, so that compat tables draw what
# 0.1.x drew; the v2 rules (NameAccessor, IndexAccessor) are deliberately stricter.


@dataclass(frozen=True)
class _Attribute:
    """0.1.x attribute lookup: an attribute beats a dict key, any callable is called, and a missing name is None."""

    name: str

    def get(self, item: Any) -> Any:
        if hasattr(item, self.name):
            value = getattr(item, self.name, '')
        elif isinstance(item, dict) and self.name in item:
            value = item[self.name]
        else:
            value = None
        return value() if callable(value) else value


def _positional(item: Any) -> Any:
    """What 0.1.x enumerated: the entry itself when it can be indexed, else its iteration (e.g. a dict's keys)."""
    if isinstance(item, Mapping) or not hasattr(type(item), '__getitem__'):
        return tuple(item)
    return item


@dataclass(frozen=True)
class _Position:
    """0.1.x positional lookup: the entry's value at index, missing past its end (strings are rows of characters)."""

    index: int

    def get(self, item: Any) -> Any:
        try:
            return _positional(item)[self.index]
        except IndexError:
            return MISSING


@dataclass(frozen=True)
class _ObjectFormatter:
    """0.1.x obj_formatter: called with the raw entry. On positional rows, only for positions the entry has."""

    func: Callable[[Any], Any]
    index: int | None = None

    def get(self, item: Any) -> Any:
        if self.index is not None and self.index >= len(_positional(item)):
            return MISSING
        return self.func(item)


def _split_spec(spec: Any) -> tuple[str, dict]:
    """A 0.1.x column spec is a header string, or a (header, options dict) tuple."""
    if isinstance(spec, tuple) and len(spec) > 1 and isinstance(spec[1], dict):
        name = spec[0]
        return (name if isinstance(name, str) else str(name)), spec[1]
    return (spec if isinstance(spec, str) else str(spec)), {}


def _names_attribute(options: dict) -> bool:
    attrib = options.get(COL_OPT_ATTRIB_NAME)
    return isinstance(attrib, str) and len(attrib) > 0


def column_from_spec(spec: Any, position: int, *, use_attribs: bool) -> Column:
    """Translate one 0.1.x column spec into a v2 Column."""
    header, options = _split_spec(spec)
    style = Style(**{field: options[key] for key, field in _STYLE_OPTIONS.items() if key in options})

    obj_formatter = options.get(COL_OPT_OBJECT_FORMATTER)
    if callable(obj_formatter):
        accessor: Any = _ObjectFormatter(obj_formatter, None if use_attribs else position)
    elif use_attribs and _names_attribute(options):
        accessor = _Attribute(options[COL_OPT_ATTRIB_NAME])
    else:
        accessor = _Position(position)

    formatter = options.get(COL_OPT_FIELD_FORMATTER)
    return Column(header, accessor=accessor, formatter=formatter if callable(formatter) else None, style=style)


def legacy_table(rows: Any,
                 columns: Any = None,
                 *,
                 row_tagger: Callable[[Any], dict | None] | None = None,
                 show_header: bool = True,
                 use_attribs: bool | None = None,
                 cell_padding: int = 1,
                 max_column_width: int = 0,
                 default_header_horiz_align: ColumnAlignment = ColumnAlignment.AlignLeft,
                 default_header_vert_align: ColumnAlignment = ColumnAlignment.AlignBottom,
                 default_cell_horiz_align: ColumnAlignment = ColumnAlignment.AlignLeft,
                 default_cell_vert_align: ColumnAlignment = ColumnAlignment.AlignTop) -> Table:
    """Build the Table 0.1.x would draw for these generate_table()/TableFormatter arguments.

    use_attribs=None detects it as generate_table() did: every column names an attribute or an object formatter.
    """
    if isinstance(rows, Iterator):
        rows = list(rows)

    # generate_table() preprocessing
    if isinstance(rows, dict):
        if not columns:
            columns = rows.keys()
        rows = list(itertools.zip_longest(*rows.values()))
    numpy = sys.modules.get('numpy')
    if not columns and numpy is not None and isinstance(rows, numpy.recarray):
        columns = rows.dtype.names
    pandas = sys.modules.get('pandas')
    if pandas is not None and isinstance(rows, pandas.DataFrame):
        if columns is None or len(columns) == 0:
            columns = rows.columns
        rows = rows.values

    if isinstance(columns, Collection) and len(columns) > 0:
        columns = list(columns)
        if use_attribs is None:
            use_attribs = all(_names_attribute(options) or callable(options.get(COL_OPT_OBJECT_FORMATTER))
                              for _, options in map(_split_spec, columns))
    else:
        show_header = False
        columns = [str(i) for i in range(max((len(row) for row in rows), default=0))]
    use_attribs = bool(use_attribs)

    model_columns = [column_from_spec(spec, i, use_attribs=use_attribs) for i, spec in enumerate(columns)]
    if use_attribs:
        for spec, column in zip(columns, model_columns, strict=True):
            _, options = _split_spec(spec)
            if not _names_attribute(options) and COL_OPT_OBJECT_FORMATTER not in options:
                raise ValueError(f'Attribute name or Object formatter is required for {column.header}')

    items = []
    row_options = []
    for entry in rows:
        if use_attribs:
            item, options = _attribute_entry(entry, row_tagger)
        else:
            item, options = _positional_entry(entry, len(columns), row_tagger)
        items.append(item)
        row_options.append(options)

    table = ingest(items, model_columns)
    table.show_header = show_header
    table.style = Style(padding=cell_padding, max_width=max_column_width,
                        header_halign=default_header_horiz_align, header_valign=default_header_vert_align,
                        cell_halign=default_cell_horiz_align, cell_valign=default_cell_vert_align)
    for row, options in zip(table.rows, row_options, strict=True):
        if ROW_OPT_TEXT_COLOR in options:
            row.style = Style(text_color=options[ROW_OPT_TEXT_COLOR])
    return table


def _tag(row_tagger: Callable[[Any], dict | None] | None, row_object: Any) -> dict:
    if row_tagger is None:
        return {}
    return dict(row_tagger(row_object) or {})  # 0.1.x crashed on None; a copy, so the tagger's dict is not changed


def _attribute_entry(entry: Any, row_tagger: Callable[[Any], dict | None] | None) -> tuple[Any, dict]:
    """Rows looked up by attribute name: an object, or an (object, options) pair."""
    if isinstance(entry, dict):
        return entry, {}  # 0.1.x did not call the row tagger for dict rows
    try:
        iter(entry)
    except TypeError:
        return entry, _tag(row_tagger, entry)
    if isinstance(entry, Sequence) and len(entry) == 2 and isinstance(entry[1], dict):
        options = _tag(row_tagger, entry[0])
        options.update(entry[1])
        return entry[0], options
    return entry, _tag(row_tagger, entry)


def _positional_entry(entry: Any, column_count: int,
                      row_tagger: Callable[[Any], dict | None] | None) -> tuple[Any, dict]:
    """Rows looked up by position, with an optional trailing options dict (from tf.Row())."""
    options = _tag(row_tagger, entry)
    values = _positional(entry)
    if len(values) == column_count + 1 and isinstance(values[column_count], dict):
        options.update(values[column_count])
    return entry, options  # the raw entry, as 0.1.x passed it to obj_formatter
