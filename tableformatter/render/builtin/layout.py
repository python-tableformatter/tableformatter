"""Layout for the built-in renderer: display text, column widths, wrapping and truncation.

Ported from the 0.1.x TableFormatter.generate_table, without its transpose step.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from ...formatting import Resolver
from ...model import Cell, Column, Row, Style, Table, WrapMode, row_cell_styles
from .text import ELLIPSIS, TableTextWrapper, ansi_wcswidth, display_width, text_wrap


@dataclass
class Layout:
    widths: list[int]
    """Content width of each column, excluding padding."""
    paddings: list[int]
    header: list[list[str]] | None
    """Wrapped header lines per column; None when the header is hidden."""
    header_height: int
    cells: list[list[list[str] | str]]
    """[row][column] -> the cell's wrapped lines; or, for plain text on one line (most cells), the text itself,
    which saves a list per cell. '' is a cell with no lines."""
    row_heights: list[int]
    column_styles: list[Style]
    """Resolved style of each column (defaults, table, column)."""
    cell_styles: list[list[Style]]
    """[row][column] -> resolved style of each cell."""
    resolve: Callable[[Column, Cell], str | Table] | None = None
    """What worked out each cell's text; later batches of a stream use it again."""
    text_is_plain: bool = False
    """No formatter is registered for str, so text cells need no resolving; for later batches too."""
    padded: tuple[bool, ...] = ()
    """Per column: its values come from a formatter made for the column (Resolver.pads), which may pad them."""


@dataclass
class Batch:
    """Rows streamed after a table's first layout, with what that layout already worked out."""

    rows: list[Row]
    column_styles: list[Style]
    resolve: Callable[[Column, Cell], str | Table]
    text_is_plain: bool = False
    padded: tuple[bool, ...] = ()


def fit_widths(widths: list[int], minimums: list[int], available: int) -> list[int]:
    """Narrow columns so that together they take at most `available` characters.

    The widest columns give way first: every column wider than a common cap is cut to the cap, and the cap is
    the largest that fits. No column goes below its minimum or below one character, so the result can still be
    too wide when there are very many columns.
    """
    if sum(widths) <= available:
        return list(widths)
    floors = [min(width, max(1, minimum)) for width, minimum in zip(widths, minimums, strict=True)]

    def fitted(cap: int) -> list[int]:
        return [max(min(width, cap), floor) for width, floor in zip(widths, floors, strict=True)]

    low, high = 0, max(widths, default=0)
    while low < high:  # the largest cap that fits
        middle = (low + high + 1) // 2
        if sum(fitted(middle)) <= available:
            low = middle
        else:
            high = middle - 1
    result = fitted(low)
    spare = available - sum(result)
    for i, width in enumerate(widths):  # hand out what rounding left over, left to right
        if spare <= 0:
            break
        if result[i] < width:
            result[i] += 1
            spare -= 1
    return result


def compute_layout(table: Table, show_header: bool, nested: Callable[[Table], str] = str, *,
                   limit: int | None = None, frame: int = 0, fixed_widths: list[int] | None = None,
                   batch: Batch | None = None) -> Layout:
    """Texts, widths and wrapping for a table.

    :param nested: draws a table that sits inside a cell
    :param limit: the most characters a whole line of the table may take, or None for no limit
    :param frame: how many of those characters the grid's borders and dividers take
    :param fixed_widths: use these column widths instead of measuring (for rows streamed after the first ones)
    :param batch: lay out these rows instead of the table's own, reusing what an earlier layout worked out
    """
    column_count = len(table.columns)
    if batch is not None:
        rows, column_styles, resolve, text_is_plain = batch.rows, batch.column_styles, batch.resolve, batch.text_is_plain
        padded = batch.padded or (False,) * column_count
    else:
        rows = table.rows
        column_styles = [table.resolve_style(i) for i in range(column_count)]
        resolver = Resolver(table)
        resolver.prepare(rows[:table.sample] if table.sample else rows)
        resolve, text_is_plain = resolver.resolve, resolver.text_is_plain
        padded = tuple(map(resolver.pads, table.columns))
    max_widths = [style.max_width or 0 for style in column_styles]

    raw_cells: list[list[list[str] | str]] = []
    whole: set[tuple[int, int]] = set()  # cells holding a drawn table: never wrapped or truncated
    whole_widths = [0] * column_count
    # With a sample, only the first rows are measured; the widths found are then frozen for the rest.
    sample = table.sample if batch is None and table.sample is not None and table.sample < len(rows) else None
    measured_rows = len(rows) if sample is None else sample
    plain_widths = [0] * column_count  # the widest plain one-line text of each column, among the measured rows
    other: list[tuple[int, int]] = []  # measured cells that are not plain one-line text: measured the long way
    raw_heights = []
    # (position, column, text in this column is drawn as it is)
    indexed_columns = [(i, column, text_is_plain and column.formatter is None) for i, column in enumerate(table.columns)]
    for row_index, row in enumerate(rows):
        row_lines: list[list[str] | str] = []
        height = 1
        row_cells = row.cells
        is_measured = row_index < measured_rows
        for i, column, plain_text in indexed_columns:
            cell = row_cells.get(column)
            if cell is None:
                cell = row.cell(column)
            shown = cell.value
            if type(shown) is str and plain_text and cell.formatter is None:
                pass  # text with no formatter anywhere: what Resolver.resolve would return, without the call
            elif type(shown := resolve(column, cell)) is not str:
                if isinstance(shown, Table):
                    lines = nested(shown).splitlines()
                    whole.add((row_index, i))
                    whole_widths[i] = max([whole_widths[i], *map(display_width, lines)])
                    row_lines.append(lines)
                    height = max(height, len(lines))
                    if is_measured:
                        other.append((row_index, i))
                    continue
                shown = str(shown)
            if shown.isascii() and shown.isprintable():  # plain text on one line (most cells): kept as it is
                row_lines.append(shown)
                if is_measured and len(shown) > plain_widths[i]:
                    plain_widths[i] = len(shown)
            else:
                lines = shown.splitlines()
                row_lines.append(lines)
                height = max(height, len(lines))
                if is_measured:
                    other.append((row_index, i))
        raw_cells.append(row_lines)
        raw_heights.append(height)

    # Resolve every cell's style first: a row or a cell may carry its own width limits.
    row_merges: dict[tuple, list[Style]] = {}
    cell_styles = [row_cell_styles(column_styles, row, table.columns, row_merges) for row in rows]
    # When no cell's width limits differ from its column's, the column's limits are the only ones (the common,
    # fast case). Rows with equal styles share one list of merged styles, so each such list is looked at once.
    uniform = True
    same_limits = {id(column_styles)}  # cell_styles keeps every list alive, so an id names one list
    for styles in cell_styles:
        if id(styles) not in same_limits:
            if not all(map(_same_limits, styles, column_styles)):
                uniform = False
                break
            same_limits.add(id(styles))

    header_lines = [(column.header or '').splitlines() or [''] for column in table.columns] if show_header else []
    if fixed_widths is None:  # given widths need no measuring (rows streamed after the first ones)
        widths = [0] * column_count
        if show_header:
            widths = [max(map(display_width, lines)) for lines in header_lines]
        measured = raw_cells if sample is None else raw_cells[:sample]
        if uniform:
            widths = [max(width, plain) for width, plain in zip(widths, plain_widths, strict=True)]
            for row_index, i in other:
                entry = raw_cells[row_index][i]
                if entry and not isinstance(entry, str):
                    widths[i] = max(widths[i], *map(display_width, entry))
            for i, style in enumerate(column_styles):
                if 0 < max_widths[i] < widths[i]:
                    widths[i] = max_widths[i]
                widths[i] = max(widths[i], style.min_width or 0)
        else:
            # The header obeys the column's limit; each cell obeys its own.
            widths = [min(width, max_widths[i]) if max_widths[i] > 0 else width for i, width in enumerate(widths)]
            for row_lines, styles in zip(measured, cell_styles, strict=False):
                for i, entry in enumerate(row_lines):
                    style = styles[i]
                    natural = len(entry) if isinstance(entry, str) else max(map(display_width, entry)) if entry else 0
                    own_max = style.max_width or 0
                    widths[i] = max(widths[i], min(natural, own_max) if own_max > 0 else natural, style.min_width or 0)
            widths = [max(width, style.min_width or 0) for width, style in zip(widths, column_styles, strict=True)]
        if sample is not None:
            widths = [max(width, 1) for width in widths]  # a later value needs at least one character to wrap into

        widths = [max(width, inner) for width, inner in zip(widths, whole_widths, strict=True)]  # tables stay whole

    # caps[i]: a width every cell of the column must fit, on top of its own maximum (None: no such width).
    caps: list[int | None] = [None] * column_count
    if fixed_widths is not None:
        widths = list(fixed_widths)
        caps = [*fixed_widths]
    elif limit is not None:
        available = limit - frame - 2 * sum(style.padding or 0 for style in column_styles)
        # A column is not narrowed below a table drawn inside it: wrapping would break the inner lines.
        floors = [max(style.min_width or 0, whole_widths[i]) for i, style in enumerate(column_styles)]
        fitted = fit_widths(widths, floors, available)
        caps = [new if new < old else None for new, old in zip(fitted, widths, strict=True)]
        widths = fitted

    header = None
    header_height = 0
    if show_header:
        header = []
        for i, lines in enumerate(header_lines):
            wrapped = []
            header_max = max_widths[i]
            cap = caps[i]
            if cap is not None and not 0 < header_max <= cap:
                header_max = cap
            for text in lines:
                wrapped.extend(text_wrap(text, width=header_max) if display_width(text) > header_max > 0 else [text])
            header.append(wrapped)
        header_height = max([1, *(len(lines) for lines in header)])

    cells: list[list[list[str] | str]] = []
    row_heights = []
    if uniform and sample is None and not any(max_widths) and not any(cap is not None for cap in caps):
        # No column has a maximum width, so nothing wraps or is truncated: the lines stand as they are.
        cells, row_heights, raw_cells = raw_cells, raw_heights, []
    for row_index, (row_lines, styles) in enumerate(zip(raw_cells, cell_styles, strict=False)):
        wrapped_row: list[list[str] | str] = []
        height = 1
        late = sample is not None and row_index >= sample
        for i, entry in enumerate(row_lines):
            style = styles[i]
            line_max = max_widths[i] if uniform else style.max_width or 0
            cap = widths[i] if late else caps[i]  # past the sample, the frozen width is the cap
            if cap is not None and not 0 < line_max <= cap:
                line_max = cap
            if isinstance(entry, str):
                if line_max <= 0 or len(entry) <= line_max:
                    wrapped_row.append(entry)  # plain text that fits (most cells)
                    continue
                entry = [entry]
            elif line_max <= 0 or (whole and (row_index, i) in whole):
                wrapped_row.append(entry)  # no maximum width (or a drawn table): nothing to wrap or measure again
                height = max(height, len(entry))
                continue
            if padded[i]:
                # Too narrow for what the column's formatter lined up: drop its padding before cutting the value.
                entry = [line.strip() if display_width(line) > line_max else line for line in entry]
            wrapped = []
            for line in entry:
                wrapped.extend(_fit_line(line, line_max, style.wrap_mode, style.wrap_prefix or ''))
            wrapped_row.append(wrapped)
            height = max(height, len(wrapped))
        cells.append(wrapped_row)
        row_heights.append(height)

    return Layout(widths=widths, paddings=[style.padding or 0 for style in column_styles], header=header,
                  header_height=header_height, cells=cells, row_heights=row_heights,
                  column_styles=column_styles, cell_styles=cell_styles, resolve=resolve, text_is_plain=text_is_plain,
                  padded=padded)


def _same_limits(style: Style, column_style: Style) -> bool:
    return style is column_style or ((style.max_width or 0) == (column_style.max_width or 0)
                                     and (style.min_width or 0) == (column_style.min_width or 0))


def _fit_line(line: str, line_max: int, wrap_mode: WrapMode | None, wrap_prefix: str) -> list[str]:
    """Wrap or truncate one line that is wider than the column's maximum width (0.1.x behaviour)."""
    line_length = display_width(line)
    if not line_length > line_max > 0:
        return [line]
    if wrap_mode == WrapMode.WRAP_WITH_INDENT:
        return TableTextWrapper(width=line_max, subsequent_indent=wrap_prefix).wrap(line)
    if wrap_mode == WrapMode.TRUNCATE_END:
        return [_head(line, line_max - ansi_wcswidth(ELLIPSIS)) + ELLIPSIS]
    if wrap_mode == WrapMode.TRUNCATE_FRONT:
        return [ELLIPSIS + _tail(line, line_max - ansi_wcswidth(ELLIPSIS))]
    if wrap_mode == WrapMode.TRUNCATE_MIDDLE:
        ell_len = ansi_wcswidth(ELLIPSIS) + 2
        half = (line_max - ell_len) // 2
        return [_head(line, half) + ' ' + ELLIPSIS + ' ' + _tail(line, half)]
    if wrap_mode == WrapMode.TRUNCATE_HARD:
        return [_head(line, line_max)]
    return text_wrap(line, width=line_max)


def _head(line: str, width: int) -> str:
    """The longest start of the line that fits the width. Plain text is sliced, exactly as 0.1.x did."""
    if line.isascii() or display_width(line[:max(width, 0)]) <= width:
        return line[:width]
    end = 0
    while end < len(line) and display_width(line[:end + 1]) <= width:
        end += 1
    return line[:end]


def _tail(line: str, width: int) -> str:
    """The longest end of the line that fits the width. Plain text is sliced, exactly as 0.1.x did."""
    if line.isascii():
        return line[display_width(line) - width:]
    start = len(line)
    while start > 0 and display_width(line[start - 1:]) <= width:
        start -= 1
    return line[start:]
