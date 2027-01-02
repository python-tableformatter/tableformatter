"""Calls the frozen 0.1.x implementation (legacy_0_1_x) with 2.0 arguments, for differential tests."""
import legacy_0_1_x as legacy

import tableformatter as tfmt
from tableformatter import compat


def spec(column):
    """A 2.0 column spec as 0.1.x understood it: Column objects become (name, options) tuples."""
    if isinstance(column, tfmt.Column):
        options = compat._options_of(column)
        return (column.header, options) if options else column.header
    return column


def entry(row):
    """A 2.0 row as 0.1.x understood it: Row objects become tuples with a trailing options dict."""
    if not isinstance(row, tfmt.Row):
        return row
    if row.style.text_color is None:
        return row.item if len(row.values) == 1 else row.values
    return (*row.values, {compat.ROW_OPT_TEXT_COLOR: row.style.text_color})


def arguments(rows, columns):
    if isinstance(rows, (list, tuple)):
        rows = [entry(row) for row in rows]
    if columns is not None and not isinstance(columns, str):
        columns = [spec(column) for column in columns]
    return rows, columns


def generate_table(rows, columns=None, grid_style=None, transpose=False, row_tagger=None):
    rows, columns = arguments(rows, columns)
    return legacy.generate_table(rows, columns, grid_style=grid_style, transpose=transpose, row_tagger=row_tagger)


def table_formatter(columns, **options):
    return legacy.TableFormatter([spec(column) for column in columns], **options)
