"""0.1.x compatibility: turn 0.1.x arguments into a v2 Table that draws exactly what 0.1.x draws.

generate_table() and TableFormatter live here. They keep the 0.1.x arguments and, for calls that give columns,
the 0.1.x way of reading values out of rows (see the accessors below), so existing calls draw the same tables.
"""
from __future__ import annotations

import copy
import itertools
import sys
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from .ingest import ingest, names_match
from .model import (
    MISSING,
    AttrAccessor,
    Column,
    ColumnAlignment,
    Row,
    Style,
    Table,
    WrapMode,
    is_scalar,
    is_series,
)
from .render.base import Renderer
from .render.builtin import BuiltinRenderer
from .render.builtin.grids import Grid, get_default_grid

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
    if isinstance(item, Mapping) or not hasattr(type(item), '__getitem__') or is_series(item):
        try:
            return tuple(item)
        except TypeError:
            return ()  # an object that is neither indexable nor iterable has no positions (0.1.x crashed here)
    return item


@dataclass(frozen=True)
class _Position:
    """0.1.x positional lookup: the entry's value at index, missing past its end (strings are rows of characters)."""

    index: int

    def get(self, item: Any) -> Any:
        kind = type(item)
        if kind is tuple or kind is list:  # nearly every row: skip the questions asked of stranger entries
            try:
                return item[self.index]
            except IndexError:
                return MISSING
        if _has_no_positions(item) and is_scalar(item):
            return item if self.index == 0 else MISSING  # a plain value is a row of one (0.1.x raised an error)
        try:
            return _positional(item)[self.index]
        except IndexError:
            return MISSING


def _has_no_positions(item: Any) -> bool:
    """An object 0.1.x could not read by position at all: neither indexable nor iterable."""
    kind = type(item)
    return not hasattr(kind, '__getitem__') and not hasattr(kind, '__iter__')


@dataclass(frozen=True)
class _NameOrPosition:
    """A plain column name: the key or attribute of that name where a row has one, else the 0.1.x position."""

    name: str
    index: int

    def get(self, item: Any) -> Any:
        if isinstance(item, Mapping):
            return item[self.name] if self.name in item else MISSING
        if _has_no_positions(item):
            if is_scalar(item):
                return item if self.index == 0 else MISSING
            return AttrAccessor(self.name).get(item)
        return _Position(self.index).get(item)  # anything 0.1.x could read by position is still read that way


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
    """A 0.1.x column spec is a header string, a (header, options dict) tuple, or (from 1.0) a Column."""
    if isinstance(spec, Column):
        return spec.header or '', _options_of(spec)
    if isinstance(spec, tuple) and len(spec) > 1 and isinstance(spec[1], dict):
        name = spec[0]
        return (name if isinstance(name, str) else str(name)), spec[1]
    return (spec if isinstance(spec, str) else str(spec)), {}


def _options_of(column: Column) -> dict:
    """A Column's settings as 0.1.x option keys."""
    options = {key: getattr(column.style, field) for key, field in _STYLE_OPTIONS.items()
               if getattr(column.style, field) is not None}
    if column.attrib is not None:
        options[COL_OPT_ATTRIB_NAME] = column.attrib
    if column.formatter is not None:
        options[COL_OPT_FIELD_FORMATTER] = column.formatter
    if column.obj_formatter is not None:
        options[COL_OPT_OBJECT_FORMATTER] = column.obj_formatter
    return options


def _names_attribute(options: dict) -> bool:
    attrib = options.get(COL_OPT_ATTRIB_NAME)
    return isinstance(attrib, str) and len(attrib) > 0


def column_from_spec(spec: Any, position: int, *, use_attribs: bool, overrides: dict | None = None) -> Column:
    """Translate one 0.1.x column spec into a bound Column. `overrides` are option keys that replace the spec's."""
    header, options = _split_spec(spec)
    if overrides:
        options = {**options, **overrides}
    style = Style(**{field: options[key] for key, field in _STYLE_OPTIONS.items() if key in options})
    if isinstance(spec, Column) and spec.style.min_width is not None:
        style.min_width = spec.style.min_width

    obj_formatter = options.get(COL_OPT_OBJECT_FORMATTER)
    if isinstance(spec, Column) and spec.accessor is not None:
        accessor: Any = spec.accessor
    elif callable(obj_formatter):
        accessor = _ObjectFormatter(obj_formatter, None if use_attribs else position)
    elif use_attribs and _names_attribute(options):
        accessor = _Attribute(options[COL_OPT_ATTRIB_NAME])
    else:
        accessor = _Position(position)

    formatter = options.get(COL_OPT_FIELD_FORMATTER)
    column = Column(header, accessor=accessor, formatter=formatter if callable(formatter) else None, style=style)
    if isinstance(spec, Column):  # what 1.0 added to Column has no 0.1.x option key: carry it over as it is
        column.nesting = spec.nesting
        column.description = spec.description
    return column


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
                 default_cell_vert_align: ColumnAlignment = ColumnAlignment.AlignTop,
                 transpose: bool = False,
                 row_show_header: bool = False,
                 column_overrides: dict[int, dict] | None = None) -> Table:
    """Build the Table for 0.1.x generate_table()/TableFormatter arguments.

    use_attribs=None detects it as generate_table() did: every column names an attribute or an object formatter.
    column_overrides maps a column position to 0.1.x option keys that replace the column spec's own.
    """
    if isinstance(rows, Iterator):
        rows = list(rows)
    style = Style(padding=cell_padding, max_width=max_column_width,
                  header_halign=default_header_horiz_align, header_valign=default_header_vert_align,
                  cell_halign=default_cell_horiz_align, cell_valign=default_cell_vert_align)

    if columns is None or (isinstance(columns, Collection) and len(columns) == 0):
        # No columns given: the same guessing as ingest().
        table = ingest(rows)
        for row in table.rows:
            if row_tagger is not None and row.style.text_color is None:
                options = _tag(row_tagger, row.item)
                if ROW_OPT_TEXT_COLOR in options:
                    row.style.text_color = options[ROW_OPT_TEXT_COLOR]
        if not show_header:
            table.show_header = False
        table.row_header = table.row_header or row_show_header
        table.style = style
        return table.transpose() if transpose else table

    # Columns given: read the rows as 0.1.x did.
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

    columns = list(columns)
    if use_attribs is None:
        use_attribs = all(_names_attribute(options) or callable(options.get(COL_OPT_OBJECT_FORMATTER))
                          for _, options in map(_split_spec, columns))
        use_attribs = use_attribs and not all(isinstance(spec, Column) and spec.accessor is not None
                                              for spec in columns)
    use_attribs = bool(use_attribs)

    overrides = column_overrides or {}
    model_columns = [column_from_spec(spec, i, use_attribs=use_attribs, overrides=overrides.get(i))
                     for i, spec in enumerate(columns)]
    if use_attribs:
        for spec, column in zip(columns, model_columns, strict=True):
            _, options = _split_spec(spec)
            if isinstance(spec, Column) and spec.accessor is not None:
                continue
            if not _names_attribute(options) and COL_OPT_OBJECT_FORMATTER not in options:
                raise ValueError(f'Attribute name or Object formatter is required for {column.header}')

    items = []
    row_styles = []
    for entry in rows:
        given = entry if isinstance(entry, Row) else None
        if use_attribs:
            item, options = _attribute_entry(given.item if given is not None else entry, row_tagger)
        elif given is not None and _is_named_row(given):
            item, options = given.item, _tag(row_tagger, given.item)  # tfmt.Row(a_dict): the dict is the row
        else:
            item, options = _positional_entry(given.values if given is not None else entry, len(columns), row_tagger)
        row_style = copy.copy(given.style) if given is not None and given.has_style() else None  # None: no style
        if ROW_OPT_TEXT_COLOR in options and (row_style is None or row_style.text_color is None):
            row_style = row_style if row_style is not None else Style()
            row_style.text_color = options[ROW_OPT_TEXT_COLOR]
        items.append(item)
        row_styles.append(row_style)

    if not use_attribs:
        _select_by_name(columns, model_columns, items)

    table = ingest(items, model_columns)
    table.default_formatters = False  # 0.1.x drew str() of every value; only guessed tables get the new defaults
    table.show_header = show_header
    table.row_header = row_show_header
    table.style = style
    for row, row_style in zip(table.rows, row_styles, strict=True):
        if row_style is not None:
            row.style = row_style
    return table.transpose() if transpose else table


def _is_named_row(row: Row) -> bool:
    """Does this tfmt.Row wrap one dict or object, to be read by key or attribute rather than as a row of one value?"""
    if len(row.values) != 1:
        return False
    item = row.values[0]
    return isinstance(item, Mapping) or (_has_no_positions(item) and not is_scalar(item))


def _select_by_name(specs: list[Any], columns: list[Column], items: list[Any]) -> None:
    """Plain column names select the key or attribute of that name on dict and object rows (new in 1.0).

    So does a column that names an attribute, beside columns that do not. Only when at least one name matches
    such a row; otherwise the columns stay positional, as in 0.1.x.
    """
    named = []
    for position, (spec, column) in enumerate(zip(specs, columns, strict=True)):
        if isinstance(column.accessor, _Position):
            options = _split_spec(spec)[1]
            name = options[COL_OPT_ATTRIB_NAME] if _names_attribute(options) else column.header
            if name:
                named.append((position, column, name))
    rows = [item for item in items if isinstance(item, Mapping) or _has_no_positions(item)]
    if named and names_match([name for _, _, name in named], rows):
        for position, column, name in named:
            column.accessor = _NameOrPosition(name, position)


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
    """Rows looked up by position, with an optional trailing options dict (from tfmt.Row())."""
    options = _tag(row_tagger, entry)
    values = _positional(entry)
    if len(values) == column_count + 1 and isinstance(values[column_count], dict):
        options.update(values[column_count])
    return entry, options  # the raw entry, as 0.1.x passed it to obj_formatter


def generate_table(rows: Any,
                   columns: Any = None,
                   grid_style: Grid | None = None,
                   transpose: bool = False,
                   row_tagger: Callable[[Any], dict | None] | None = None,
                   *,
                   renderer: Renderer | None = None) -> str:
    """Draw a table from rows and, optionally, columns.

    :param rows: the data: an iterable of rows, a dict of columns, a DataFrame, a numpy array...
    :param columns: column headers, tfmt.Column objects, or 0.1.x (name, options) tuples
    :param grid_style: the grid for the built-in renderer; the default grid when None
    :param transpose: show columns as rows
    :param row_tagger: called with each row; returns a dict of row options such as ROW_OPT_TEXT_COLOR
    :param renderer: draw with this renderer instead of the built-in one (grid_style is then ignored)
    """
    table = legacy_table(rows, columns, row_tagger=row_tagger, transpose=transpose)
    return (renderer if renderer is not None else BuiltinRenderer(grid=grid_style)).render(table)


class TableFormatter:
    """A reusable table definition: columns and options first, then generate_table(entries) for each data set."""

    COL_OPT_WIDTH = COL_OPT_WIDTH
    COL_OPT_WRAP_MODE = COL_OPT_WRAP_MODE
    COL_OPT_WRAP_INDENT_PREFIX = COL_OPT_WRAP_INDENT_PREFIX
    COL_OPT_FIELD_FORMATTER = COL_OPT_FIELD_FORMATTER
    COL_OPT_OBJECT_FORMATTER = COL_OPT_OBJECT_FORMATTER
    COL_OPT_HEADER_HALIGN = COL_OPT_HEADER_HALIGN
    COL_OPT_HEADER_VALIGN = COL_OPT_HEADER_VALIGN
    COL_OPT_CELL_HALIGN = COL_OPT_CELL_HALIGN
    COL_OPT_CELL_VALIGN = COL_OPT_CELL_VALIGN
    COL_OPT_CELL_PADDING = COL_OPT_CELL_PADDING
    COL_OPT_ATTRIB_NAME = COL_OPT_ATTRIB_NAME

    ROW_OPT_TEXT_COLOR = ROW_OPT_TEXT_COLOR
    ROW_OPT_TEXT_BACKGROUND = ROW_OPT_TEXT_BACKGROUND

    TABLE_OPT_TRANSPOSE = 'table.transpose'
    TABLE_OPT_ROW_HEADER = 'table.row.header'

    def __init__(self,
                 columns: Collection[Any],
                 cell_padding: int = 1,
                 max_column_width: int = 0,
                 default_header_horiz_align: ColumnAlignment = ColumnAlignment.AlignLeft,
                 default_header_vert_align: ColumnAlignment = ColumnAlignment.AlignBottom,
                 default_cell_horiz_align: ColumnAlignment = ColumnAlignment.AlignLeft,
                 default_cell_vert_align: ColumnAlignment = ColumnAlignment.AlignTop,
                 grid_style: Grid | None = None,
                 show_header: bool = True,
                 use_attribs: bool = False,
                 transpose: bool = False,
                 row_show_header: bool = False,
                 row_tagger: Callable[[Any], dict | None] | None = None,
                 *,
                 renderer: Renderer | None = None) -> None:
        self._columns = list(columns)
        self._column_names = [_split_spec(spec)[0] for spec in self._columns]
        self._column_overrides: dict[int, dict] = {}
        self._renderer = renderer if renderer is not None else BuiltinRenderer(
            grid=grid_style if grid_style is not None else get_default_grid())
        self._options: dict[str, Any] = {
            'cell_padding': cell_padding,
            'max_column_width': max_column_width,
            'default_header_horiz_align': default_header_horiz_align,
            'default_header_vert_align': default_header_vert_align,
            'default_cell_horiz_align': default_cell_horiz_align,
            'default_cell_vert_align': default_cell_vert_align,
            'show_header': show_header,
            'use_attribs': use_attribs,
            'row_show_header': row_show_header,
            'row_tagger': row_tagger,
        }
        self._transpose = transpose
        if use_attribs:
            self.table([])  # reports a column with neither an attribute nor an object formatter now, as 0.1.x did

    def set_default_header_alignment(self,
                                     horiz_align: ColumnAlignment = ColumnAlignment.AlignLeft,
                                     vert_align: ColumnAlignment = ColumnAlignment.AlignBottom) -> None:
        """Set the default header alignment for all columns."""
        self._options['default_header_horiz_align'] = horiz_align
        self._options['default_header_vert_align'] = vert_align

    def set_default_cell_alignment(self,
                                   horiz_align: ColumnAlignment = ColumnAlignment.AlignLeft,
                                   vert_align: ColumnAlignment = ColumnAlignment.AlignTop) -> None:
        """Set the default cell alignment for all columns."""
        self._options['default_cell_horiz_align'] = horiz_align
        self._options['default_cell_vert_align'] = vert_align

    def set_formatter(self, column: int | str, format_function: Callable[[Any], str]) -> None:
        """Set the formatter of one column, given by position or by name. It receives the cell value."""
        self._set_column_option(column, COL_OPT_FIELD_FORMATTER, format_function)

    def set_header_alignment(self,
                             column: int | str,
                             horiz_align: ColumnAlignment = ColumnAlignment.AlignLeft,
                             vert_align: ColumnAlignment = ColumnAlignment.AlignBottom) -> None:
        """Set the header alignment of one column, given by position or by name."""
        self._set_column_option(column, COL_OPT_HEADER_HALIGN, horiz_align)
        self._set_column_option(column, COL_OPT_HEADER_VALIGN, vert_align)

    def set_cell_alignment(self,
                           column: int | str,
                           horiz_align: ColumnAlignment = ColumnAlignment.AlignLeft,
                           vert_align: ColumnAlignment = ColumnAlignment.AlignTop) -> None:
        """Set the cell alignment of one column, given by position or by name."""
        self._set_column_option(column, COL_OPT_CELL_HALIGN, horiz_align)
        self._set_column_option(column, COL_OPT_CELL_VALIGN, vert_align)

    def table(self, entries: Any, force_transpose: bool = False) -> Table:
        """The Table model for these entries, to adjust or to render another way."""
        return legacy_table(entries, self._columns, transpose=self._transpose or force_transpose,
                            column_overrides=self._column_overrides, **self._options)

    def generate_table(self, entries: Any, force_transpose: bool = False) -> str:
        """Draw the table for these entries."""
        return self._renderer.render(self.table(entries, force_transpose))

    def _set_column_option(self, column: int | str, option_name: str, value: Any) -> None:
        if isinstance(column, str):
            if column not in self._column_names:
                raise ValueError('Invalid column name: ' + column)
            column = self._column_names.index(column)
        if not 0 <= column < len(self._columns):
            raise IndexError('Invalid column position: ' + str(column))
        self._column_overrides.setdefault(column, {})[option_name] = value


__all__ = ["TableFormatter", "WrapMode", "column_from_spec", "generate_table", "legacy_table"]
