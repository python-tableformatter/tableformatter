"""The built-in renderer: draws a Table as text with a grid style.

The drawing is ported from the 0.1.x TableFormatter.generate_table so that output is identical.
"""
from __future__ import annotations

import copy
import dataclasses
import shutil
from collections.abc import Iterable, Iterator

from ...colors import Palette, TableColors
from ...model import ColumnAlignment, Row, Table
from .grids import Grid, InnerGrid, get_default_grid
from .layout import Batch, Layout, compute_layout
from .text import ansi_wcswidth, pad_to_width


def _fill(char: str, width: int) -> str:
    # An empty fill character pads with spaces, as str.format does. Sparse grids rely on this.
    return '{0:{pad}<{width}}'.format('', pad=char, width=width)


def _mapped_line(line: int, height: int, lines: list[str], valign: ColumnAlignment | None) -> int:
    """Which of a cell's lines is drawn on line `line` of a row `height` lines tall."""
    if len(lines) == height or valign == ColumnAlignment.AlignTop:
        return line
    if valign == ColumnAlignment.AlignBottom:
        return line - (height - len(lines))
    return line - int((height - len(lines)) / 2)


class BuiltinRenderer:
    """Draws tables as text.

    :param grid: the grid style; the default grid at render time when None
    :param palette: a Palette or a colour library name ('colored', 'colorama', 'none'); the global TableColors at
        render time when None
    :param width: the most characters a line may take: a number, or "terminal" for the terminal's width at
        render time. Overrides the table's own max_table_width. None: the table's setting.
    """

    def __init__(self, grid: Grid | None = None, palette: Palette | str | None = None,
                 width: int | str | None = None) -> None:
        if isinstance(width, str) and width != "terminal":
            raise ValueError(f'width must be a number or "terminal", not {width!r}')
        self.grid = grid
        self.palette = Palette.for_library(palette) if isinstance(palette, str) else palette
        self.width = width

    def render(self, table: Table) -> str:
        return ''.join(self.stream(table))

    def stream(self, table: Table, more_rows: Iterable[list[Row]] = ()) -> Iterator[str]:
        """Draw a table in pieces: first everything up to its last row, then each later batch of rows as it
        arrives from `more_rows`, then the bottom border.

        Rows in `more_rows` are drawn with the column widths of the first piece; wider values wrap or truncate.
        """
        if not table.columns:
            return
        palette = self.palette if self.palette is not None else TableColors.palette()
        grid = copy.copy(self.grid if self.grid is not None else get_default_grid())
        grid.palette = palette  # on a copy, so the caller's grid is never changed
        show_header = table.header_visible() and grid.show_header
        wanted = table.max_table_width if self.width is None else self.width
        limit = shutil.get_terminal_size().columns if wanted == "terminal" else wanted
        assert not isinstance(limit, str)  # "terminal" is the only text a width may be
        frame = 0
        if limit is not None:
            frame = (ansi_wcswidth(grid.border_left_span(None)) if grid.border_left else 0) \
                + (ansi_wcswidth(grid.border_right_span(None)) if grid.border_right else 0) \
                + ((len(table.columns) - 1) * ansi_wcswidth(grid.col_divider_span(None)) if grid.col_divider else 0)
        layout = compute_layout(table, show_header, nested=self._nested, limit=limit, frame=frame)
        drawing = _Drawing(grid, layout, table.row_header, palette)
        yield drawing.top() + drawing.rows()

        drawn = len(table.rows)
        assert layout.resolve is not None
        for rows in more_rows:
            batch = Batch(rows, layout.column_styles, layout.resolve, layout.text_is_plain, layout.padded)
            batch_layout = compute_layout(table, False, nested=self._nested, fixed_widths=layout.widths, batch=batch)
            yield _Drawing(grid, batch_layout, table.row_header, palette, first_row=drawn, rules=drawing.rules).rows()
            drawn += len(rows)
        yield drawing.bottom()

    def _nested(self, table: Table) -> str:
        """A table that sits inside a cell: drawn with inner lines only."""
        palette = self.palette if self.palette is not None else TableColors.palette()
        reset, bg_reset = palette.reset, palette.bg_reset
        if bg_reset and reset.endswith(bg_reset) and len(reset) > len(bg_reset):
            # The heading's reset must not end the background of the row this table sits in.
            palette = dataclasses.replace(palette, reset=reset[:-len(bg_reset)])
        lines = BuiltinRenderer(grid=InnerGrid(), palette=palette).render(table).splitlines()
        if table.columns and min(table.resolve_style(0).padding or 0, table.resolve_style(-1).padding or 0) >= 1:
            lines = [line[1:-1] for line in lines]  # the outer cell already pads the edges
        return '\n'.join(lines)


ANSI_RESET = '\x1b[0m'


class _Drawing:
    """Draws one layout. `first_row` is the table-wide index of the layout's first row (for streamed batches)."""

    def __init__(self, grid: Grid, layout: Layout, row_header: bool, palette: Palette, first_row: int = 0,
                 rules: dict[tuple, str] | None = None) -> None:
        self.rules = rules if rules is not None else {}  # horizontal lines already drawn for these column widths
        self.grid = grid
        self.layout = layout
        self.row_header = row_header
        self.palette = palette
        self.first_row = first_row
        self.out: list[str] = []
        self.pads = [' ' * padding for padding in layout.paddings]

    def _take(self) -> str:
        text = ''.join(self.out)
        self.out = []
        return text

    def top(self) -> str:
        """The top border, the header and the line under it."""
        grid = self.grid
        if grid.border_top:
            self._rule(grid.border_top_left, grid.border_top_span, grid.border_top_col_divider,
                       grid.border_top_header_col_divider, grid.border_top_right)
        if self.layout.header is not None:
            self._header()
            if grid.border_header_divider:
                self._rule(grid.border_left_header_divider, grid.border_header_divider_span,
                           grid.border_header_col_divider, grid.border_header_header_col_divider,
                           grid.border_right_header_divider)
        return self._take()

    def rows(self) -> str:
        """Every row of the layout, each after a row divider unless it is the table's first row."""
        grid = self.grid
        for index in range(len(self.layout.cells)):
            if self.first_row + index > 0 and grid.row_divider:
                self._rule(grid.border_left_row_divider, grid.row_divider_span, grid.row_divider_col_divider,
                           grid.row_divider_header_col_divider, grid.border_right_row_divider)
            self._row(index)
        return self._take()

    def bottom(self) -> str:
        grid = self.grid
        if grid.border_bottom:
            self._rule(grid.border_bottom_left, grid.border_bottom_span, grid.border_bottom_col_divider,
                       grid.border_bottom_header_col_divider, grid.border_bottom_right)
        return self._take()

    def _rule(self, left: str, span: str, divider: str, header_divider: str, right: str) -> None:
        """A horizontal line: top border, header divider, row divider or bottom border."""
        key = (left, span, divider, header_divider, right)
        rule = self.rules.get(key)
        if rule is None:
            grid, out = self.grid, []
            if grid.border_left:
                out.append(left)
            for i, width in enumerate(self.layout.widths):
                if i > 0 and grid.col_divider:
                    out.append(header_divider if i == 1 and self.row_header else divider)
                out.append(_fill(span, width + 2 * self.layout.paddings[i]))
            if grid.border_right:
                out.append(right)
            out.append('\n')
            rule = self.rules[key] = ''.join(out)
        self.out.append(rule)

    def _divider(self, column_index: int, row_index: int | None) -> None:
        if column_index > 0 and self.grid.col_divider:
            if column_index == 1 and self.row_header:
                self.out.append(self.grid.header_col_divider_span(row_index))
            else:
                self.out.append(self.grid.col_divider_span(row_index))

    def _header(self) -> None:
        grid, out, layout = self.grid, self.out, self.layout
        assert layout.header is not None
        styles = layout.column_styles
        for line in range(layout.header_height):
            if grid.border_left:
                out.append(grid.border_left_span(None))
            for i, lines in enumerate(layout.header):
                self._divider(i, None)
                pad = ' ' * layout.paddings[i]
                out.append(pad)
                mapped = _mapped_line(line, layout.header_height, lines, styles[i].header_valign)
                if 0 <= mapped < len(lines):
                    text = pad_to_width(lines[mapped], pad_char=grid.cell_pad_char,
                                        align=styles[i].header_halign, width=layout.widths[i])
                    out.append(self.palette.bold + text + self.palette.reset)
                else:
                    out.append(_fill(grid.cell_pad_char, layout.widths[i]))
                out.append(pad)
            if grid.border_right:
                out.append(grid.border_right_span(None))
            out.append('\n')

    def _row(self, index: int) -> None:
        grid, out, layout = self.grid, self.out, self.layout
        cells = layout.cells[index]
        height = layout.row_heights[index]
        styles = layout.cell_styles[index]
        row_index = self.first_row + index  # grids colour alternate rows by the table-wide index
        # A grid's edges and dividers depend on the row only, so they are asked for once per row.
        left = grid.border_left_span(row_index) if grid.border_left else ''
        right = (grid.border_right_span(row_index) if grid.border_right else '') + '\n'
        divided = grid.col_divider and len(cells) > 1
        divider = grid.col_divider_span(row_index) if divided else ''
        first_divider = grid.header_col_divider_span(row_index) if divided and self.row_header else divider
        pads, widths, pad_char = self.pads, layout.widths, grid.cell_pad_char
        simple_pad = len(pad_char) == 1
        for line in range(height):
            parts = [left]  # one string per drawn line goes to the output, not one per piece
            append = parts.append
            for i, lines in enumerate(cells):
                style = styles[i]
                if height == 1 and type(lines) is str:
                    text = lines  # plain text on the row's only line (most cells)
                else:
                    cell_lines = ([lines] if lines else []) if isinstance(lines, str) else lines
                    mapped = _mapped_line(line, height, cell_lines, style.cell_valign)
                    text = cell_lines[mapped] if 0 <= mapped < len(cell_lines) else ''
                color = style.text_color or ''
                colorize = bool(color) and bool(text.strip())
                if simple_pad and text.isascii() and text.isprintable():  # plain text: padded here, not by a call
                    room = widths[i] - len(text)
                    if room > 0:
                        align = style.cell_halign
                        if align is ColumnAlignment.AlignLeft or align is None:
                            text += pad_char * room
                        elif align is ColumnAlignment.AlignRight:
                            text = pad_char * room + text
                        else:
                            text = pad_to_width(text, pad_char=pad_char, align=align, width=widths[i])
                else:
                    text = pad_to_width(text, pad_char=pad_char, align=style.cell_halign, width=widths[i])
                pad = pads[i]
                if i:
                    append(first_divider if i == 1 else divider)
                if colorize:
                    # With no colour library the palette has no reset; an escape-code colour still must end here.
                    append(pad + color + text + pad + (self.palette.reset or (ANSI_RESET if '\x1b' in color else '')))
                else:
                    append(pad + text + pad)
            append(right)
            out.append(''.join(parts))
