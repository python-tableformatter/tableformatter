#!/usr/bin/env python
"""Grids (the lines of a table) and colours.

Grids: AlternatingRowGrid (the default: no lines between rows, alternate rows shaded), FancyGrid (box-drawing
lines everywhere), SparseGrid (no lines at all), InnerGrid (inner lines only). Subclass tfmt.Grid for your own.

Colours are plain escape-sequence strings. tfmt.TableColors holds a small named set taken from the `colorama` or
`colored` library when one is installed; a tfmt.Palette is the same set as a value you can pass to one renderer.
"""
import tableformatter as tfmt

rows = [("Alice", 30, "Oslo"), ("Bob", 4, "Rome"), ("Carol", 51, "Lima"), ("Dave", 27, "Cairo")]
columns = ["Name", "Age", "City"]

# Colours from a library, chosen explicitly so this example prints the same in a terminal and in a pipe.
# (Left alone, tableformatter picks `colored` or `colorama` if installed. `colored` prints nothing unless the
# output is a terminal.)
try:
    tfmt.TableColors.set_color_library("colorama")
except ImportError:
    tfmt.TableColors.set_color_library("none")
    print("(colorama is not installed: the colour examples below print without colour)\n")

print("--- the default grid: AlternatingRowGrid (shaded alternate rows)")
print(tfmt.generate_table(rows, columns))

print("--- tfmt.FancyGrid()")
print(tfmt.generate_table(rows, columns, grid_style=tfmt.FancyGrid()))

print("--- tfmt.SparseGrid(): no lines, and no header row")
print(tfmt.generate_table(rows, columns, grid_style=tfmt.SparseGrid()))

print("--- tfmt.InnerGrid(): inner lines only (also used for tables nested in cells)")
print(tfmt.generate_table(rows, columns, grid_style=tfmt.InnerGrid()))

print("--- AlternatingRowGrid with your own two backgrounds")
print(tfmt.generate_table(rows, columns, grid_style=tfmt.AlternatingRowGrid("\x1b[44m", "\x1b[45m")))


# --- your own grid: override the pieces you want. Every piece is an attribute or a small method.
class AsciiGrid(tfmt.FancyGrid):
    def __init__(self):
        super().__init__()
        for name, value in vars(self).items():   # every corner and junction is a one-character attribute
            if isinstance(value, str) and value and name != "cell_pad_char":
                setattr(self, name, "+")
        self.border_top_span = self.border_bottom_span = self.border_header_divider_span = "="
        self.row_divider_span = "-"

    # The vertical lines are methods, because a grid may draw them differently on each row.
    def border_left_span(self, row_index):
        return "|"

    def border_right_span(self, row_index):
        return "|"

    def col_divider_span(self, row_index):
        return "|"

    def header_col_divider_span(self, row_index):
        return "#"


print("--- a custom grid class")
print(tfmt.generate_table(rows, columns, grid_style=AsciiGrid()))
ascii_table = tfmt.ingest(rows, columns)
ascii_table.row_header = True
print(ascii_table.render(tfmt.BuiltinRenderer(grid=AsciiGrid())))

# --- set the default grid for every later table.
tfmt.set_default_grid(tfmt.FancyGrid())

# --- named colours.
colors = tfmt.TableColors
print("--- row colours from tfmt.TableColors (TEXT_COLOR_RED, _GREEN, _BLUE, _YELLOW, _WHITE)")
print(tfmt.generate_table([
    tfmt.Row("red", "TEXT_COLOR_RED", text_color=colors.TEXT_COLOR_RED),
    tfmt.Row("green", "TEXT_COLOR_GREEN", text_color=colors.TEXT_COLOR_GREEN),
    tfmt.Row("blue", "TEXT_COLOR_BLUE", text_color=colors.TEXT_COLOR_BLUE),
    tfmt.Row("yellow", "TEXT_COLOR_YELLOW", text_color=colors.TEXT_COLOR_YELLOW),
    ("none", "a plain tuple"),
], ["Colour", "Constant"]))

# --- text that already contains escape sequences is measured by what shows, so columns still line up.
bold, reset = "\x1b[1m", "\x1b[0m"
print("--- escape sequences inside cell text do not disturb the widths")
print(tfmt.generate_table([(f"{bold}bold{reset} then plain", 1), ("all plain", 22)], ["Text", "N"]))

# --- wide characters are measured by their display width too.
print("--- wide (East Asian) characters and emoji")
print(tfmt.generate_table([("日本語", "Japanese"), ("한국어", "Korean"), ("🎄🎁", "emoji")], ["Text", "What"]))

# --- a palette for one renderer, leaving the global setting alone.
table = tfmt.ingest(rows, columns)
print("--- BuiltinRenderer(palette='none'): the default grid without any colour")
print(table.render(tfmt.BuiltinRenderer(grid=tfmt.AlternatingRowGrid(), palette="none")))
print("--- BuiltinRenderer(palette=tfmt.Palette(...)): your own colours for the grid's shading and header")
mine = tfmt.Palette(bg_row="\x1b[48;5;236m", bg_reset="\x1b[49m", bold="\x1b[4m", reset="\x1b[0m")
print(table.render(tfmt.BuiltinRenderer(grid=tfmt.AlternatingRowGrid(), palette=mine)))
