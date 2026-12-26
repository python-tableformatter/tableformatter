"""Layout for the built-in renderer: display text, column widths, wrapping and truncation.

Ported from the 0.1.x TableFormatter.generate_table, without its transpose step.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from ...formatting import Resolver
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


def compute_layout(table: Table, show_header: bool, nested: Callable[[Table], str] = str) -> Layout:
    """Texts, widths and wrapping for a table. `nested` draws a table that sits inside a cell."""
    column_count = len(table.columns)
    column_styles = [table.resolve_style(i) for i in range(column_count)]
    max_widths = [style.max_width or 0 for style in column_styles]

    resolve = Resolver(table).resolve
    raw_cells = []
    for row in table.rows:
        row_lines = []
        for column in table.columns:
            shown = resolve(column, row.cell(column))
            if type(shown) is not str:
                shown = nested(shown) if isinstance(shown, Table) else str(shown)
            row_lines.append(shown.splitlines())
        raw_cells.append(row_lines)

    # Resolve every cell's style first: a row or a cell may carry its own width limits.
    row_merges: dict[tuple, list[Style]] = {}
    cell_styles = [row_cell_styles(column_styles, row, table.columns, row_merges) for row in table.rows]
    # When no cell differs from its column, the column's limits are the only ones (the common, fast case).
    uniform = all(style is column_styles[i] for styles in cell_styles for i, style in enumerate(styles))

    widths = [0] * column_count
    header_lines = [(column.header or '').splitlines() or [''] for column in table.columns]
    if show_header:
        widths = [max(map(display_width, lines)) for lines in header_lines]
    # With a sample, only the first rows are measured; the widths found are then frozen for the rest.
    sample = table.sample if table.sample is not None and table.sample < len(raw_cells) else None
    measured = raw_cells if sample is None else raw_cells[:sample]
    if uniform:
        for row_lines in measured:
            for i, lines in enumerate(row_lines):
                if lines:
                    widths[i] = max(widths[i], *map(display_width, lines))
        for i, style in enumerate(column_styles):
            if 0 < max_widths[i] < widths[i]:
                widths[i] = max_widths[i]
            widths[i] = max(widths[i], style.min_width or 0)
    else:
        # The header obeys the column's limit; each cell obeys its own.
        widths = [min(width, max_widths[i]) if max_widths[i] > 0 else width for i, width in enumerate(widths)]
        for row_lines, styles in zip(measured, cell_styles, strict=False):
            for i, lines in enumerate(row_lines):
                style = styles[i]
                natural = max(map(display_width, lines)) if lines else 0
                limit = style.max_width or 0
                widths[i] = max(widths[i], min(natural, limit) if limit > 0 else natural, style.min_width or 0)
        widths = [max(width, style.min_width or 0) for width, style in zip(widths, column_styles, strict=True)]
    if sample is not None:
        widths = [max(width, 1) for width in widths]  # a later value needs at least one character to wrap into

    header = None
    header_height = 0
    if show_header:
        header = []
        for i, lines in enumerate(header_lines):
            wrapped = []
            for text in lines:
                wrapped.extend(text_wrap(text, width=max_widths[i]) if display_width(text) > max_widths[i] > 0 else [text])
            header.append(wrapped)
        header_height = max([1, *(len(lines) for lines in header)])

    cells = []
    row_heights = []
    for row_index, (row_lines, styles) in enumerate(zip(raw_cells, cell_styles, strict=True)):
        wrapped_row = []
        late = sample is not None and row_index >= sample
        for i, lines in enumerate(row_lines):
            style = styles[i]
            line_max = max_widths[i] if uniform else style.max_width or 0
            if late and not 0 < line_max <= widths[i]:
                line_max = widths[i]  # past the sample: fit the frozen width
            if line_max <= 0:
                wrapped_row.append(lines)  # no maximum width: nothing to wrap or measure again
                continue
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
