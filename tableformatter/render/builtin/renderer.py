"""The built-in renderer: draws a Table as text with a grid style.

The drawing is ported from the 0.1.x TableFormatter.generate_table so that output is identical.
"""
from __future__ import annotations

import copy

from ...colors import Palette, TableColors
from ...model import ColumnAlignment, Table
from .grids import Grid, InnerGrid, get_default_grid
from .layout import Layout, compute_layout
from .text import pad_to_width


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

    With no grid given, the default grid at render time is used. The palette may be a Palette or a colour
    library name ('colored', 'colorama', 'none'); with none given, the global TableColors at render time is used.
    """

    def __init__(self, grid: Grid | None = None, palette: Palette | str | None = None) -> None:
        self.grid = grid
        self.palette = Palette.for_library(palette) if isinstance(palette, str) else palette

    def render(self, table: Table) -> str:
        if not table.columns:
            return ''
        palette = self.palette if self.palette is not None else TableColors.palette()
        grid = copy.copy(self.grid if self.grid is not None else get_default_grid())
        grid.palette = palette  # on a copy, so the caller's grid is never changed
        show_header = table.header_visible() and grid.show_header
        layout = compute_layout(table, show_header, nested=self._nested)
        return _Drawing(table, grid, layout, table.row_header, palette).draw()

    def _nested(self, table: Table) -> str:
        """A table that sits inside a cell: drawn with inner lines only."""
        lines = BuiltinRenderer(grid=InnerGrid(), palette=self.palette).render(table).splitlines()
        if table.columns and min(table.resolve_style(0).padding or 0, table.resolve_style(-1).padding or 0) >= 1:
            lines = [line[1:-1] for line in lines]  # the outer cell already pads the edges
        return '\n'.join(lines)


class _Drawing:
    def __init__(self, table: Table, grid: Grid, layout: Layout, row_header: bool, palette: Palette) -> None:
        self.table = table
        self.grid = grid
        self.layout = layout
        self.row_header = row_header
        self.palette = palette
        self.out: list[str] = []

    def draw(self) -> str:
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
        for row_index in range(len(self.layout.cells)):
            if row_index > 0 and grid.row_divider:
                self._rule(grid.border_left_row_divider, grid.row_divider_span, grid.row_divider_col_divider,
                           grid.row_divider_header_col_divider, grid.border_right_row_divider)
            self._row(row_index)
        if grid.border_bottom:
            self._rule(grid.border_bottom_left, grid.border_bottom_span, grid.border_bottom_col_divider,
                       grid.border_bottom_header_col_divider, grid.border_bottom_right)
        return ''.join(self.out)

    def _rule(self, left: str, span: str, divider: str, header_divider: str, right: str) -> None:
        """A horizontal line: top border, header divider, row divider or bottom border."""
        grid, out = self.grid, self.out
        if grid.border_left:
            out.append(left)
        for i, width in enumerate(self.layout.widths):
            if i > 0 and grid.col_divider:
                out.append(header_divider if i == 1 and self.row_header else divider)
            out.append(_fill(span, width + 2 * self.layout.paddings[i]))
        if grid.border_right:
            out.append(right)
        out.append('\n')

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

    def _row(self, row_index: int) -> None:
        grid, out, layout = self.grid, self.out, self.layout
        cells = layout.cells[row_index]
        height = layout.row_heights[row_index]
        styles = layout.cell_styles[row_index]
        for line in range(height):
            if grid.border_left:
                out.append(grid.border_left_span(row_index))
            for i, lines in enumerate(cells):
                self._divider(i, row_index)
                pad = ' ' * layout.paddings[i]
                out.append(pad)
                mapped = _mapped_line(line, height, lines, styles[i].cell_valign)
                text = lines[mapped] if 0 <= mapped < len(lines) else ''
                color = styles[i].text_color or ''
                colorize = bool(text.strip()) and bool(color)
                text = pad_to_width(text, pad_char=grid.cell_pad_char, align=styles[i].cell_halign,
                                    width=layout.widths[i])
                out.append(color + text if colorize else text)
                out.append(pad)
                if colorize:
                    out.append(self.palette.reset)
            if grid.border_right:
                out.append(grid.border_right_span(row_index))
            out.append('\n')
