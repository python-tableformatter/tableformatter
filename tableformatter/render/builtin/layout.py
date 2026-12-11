"""Layout for the built-in renderer: display text, column widths, wrapping and truncation.

Ported from the 0.1.x TableFormatter.generate_table, without its transpose step.
"""
from __future__ import annotations

from dataclasses import dataclass

from ...formatting import cell_text
from ...model import Style, Table, WrapMode, row_cell_styles
from .text import ELLIPSIS, TableTextWrapper, ansi_wcswidth, display_width, text_wrap


@dataclass
class Layout:
    widths: list[int]
    """Content width of each column, excluding padding."""
    paddings: list[int]
    header: list[list[str]] | None
    """Wrapped header lines per column; None when the header is hidden."""
    header_height: int
    cells: list[list[list[str]]]
    """[row][column] -> wrapped lines."""
    row_heights: list[int]
    column_styles: list[Style]
    """Resolved style of each column (defaults, table, column)."""
    cell_styles: list[list[Style]]
    """[row][column] -> resolved style of each cell."""


def compute_layout(table: Table, show_header: bool) -> Layout:
    column_count = len(table.columns)
    column_styles = [table.resolve_style(i) for i in range(column_count)]
    max_widths = [style.max_width or 0 for style in column_styles]

    raw_cells = [[cell_text(column, row.cell(column)).splitlines() for column in table.columns]
                 for row in table.rows]

    widths = [0] * column_count
    if show_header:
        widths = [display_width(column.header or '') for column in table.columns]
    for row in raw_cells:
        for i, lines in enumerate(row):
            if lines:
                widths[i] = max(widths[i], *map(display_width, lines))
    for i, style in enumerate(column_styles):
        if 0 < max_widths[i] < widths[i]:
            widths[i] = max_widths[i]
        widths[i] = max(widths[i], style.min_width or 0)

    header = None
    header_height = 0
    if show_header:
        header = []
        for i, column in enumerate(table.columns):
            text = column.header or ''
            header.append(text_wrap(text, width=max_widths[i]) if display_width(text) > max_widths[i] > 0 else [text])
        header_height = max([1, *(len(lines) for lines in header)])

    cells = []
    row_heights = []
    cell_styles = []
    row_merges: dict[tuple, list[Style]] = {}
    for row, row_lines in zip(table.rows, raw_cells, strict=True):
        wrapped_row = []
        styles = row_cell_styles(column_styles, row, table.columns, row_merges)
        cell_styles.append(styles)
        for i, lines in enumerate(row_lines):
            line_max = max_widths[i]
            if line_max <= 0:
                wrapped_row.append(lines)  # no maximum width: nothing to wrap or measure again
                continue
            style = styles[i]
            wrapped = []
            for line in lines:
                wrapped.extend(_fit_line(line, line_max, style.wrap_mode, style.wrap_prefix or ''))
            wrapped_row.append(wrapped)
        cells.append(wrapped_row)
        row_heights.append(max([1, *(len(lines) for lines in wrapped_row)]))

    return Layout(widths=widths, paddings=[style.padding or 0 for style in column_styles], header=header,
                  header_height=header_height, cells=cells, row_heights=row_heights,
                  column_styles=column_styles, cell_styles=cell_styles)


def _fit_line(line: str, line_max: int, wrap_mode: WrapMode | None, wrap_prefix: str) -> list[str]:
    """Wrap or truncate one line that is wider than the column's maximum width (0.1.x behaviour)."""
    line_length = display_width(line)
    if not line_length > line_max > 0:
        return [line]
    if wrap_mode == WrapMode.WRAP_WITH_INDENT:
        return TableTextWrapper(width=line_max, subsequent_indent=wrap_prefix).wrap(line)
    if wrap_mode == WrapMode.TRUNCATE_END:
        return [line[:(line_max - ansi_wcswidth(ELLIPSIS))] + ELLIPSIS]
    if wrap_mode == WrapMode.TRUNCATE_FRONT:
        return [ELLIPSIS + line[line_length - line_max + ansi_wcswidth(ELLIPSIS):]]
    if wrap_mode == WrapMode.TRUNCATE_MIDDLE:
        ell_len = ansi_wcswidth(ELLIPSIS) + 2
        half = (line_max - ell_len) // 2
        return [line[:half] + ' ' + ELLIPSIS + ' ' + line[line_length - half:]]
    if wrap_mode == WrapMode.TRUNCATE_HARD:
        return [line[:line_max]]
    return text_wrap(line, width=line_max)
