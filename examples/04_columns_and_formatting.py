#!/usr/bin/env python
"""Columns: headers, widths, wrapping, alignment, formatters, and options for single rows and cells.

When the guess is close but not what you want, pass `columns`. A column is a header string, or a tfmt.Column with
options. Everything here works with tfmt.generate_table() (a string) and tfmt.ingest() (a Table).
"""
import tableformatter as tfmt

tfmt.set_default_grid(tfmt.FancyGrid())
GREEN, RED, BOLD = "\x1b[32m", "\x1b[31m", "\x1b[1m"

rows = [
    ("Widget", 1234567, 0.5, "A small part used in the assembly of larger parts, shipped in boxes of twelve"),
    ("Sprocket", 98, 12.25, "Toothed wheel"),
    ("Flux capacitor", 3, 1955.1121, "Requires 1.21 gigawatts"),
]

# --- headers only: one name per position.
print("--- header names")
print(tfmt.generate_table(rows, ["Item", "Stock", "Price", "Notes"]))

# --- widths, wrapping, alignment and formatters.
columns = [
    tfmt.Column("Item", width=10, wrap_mode=tfmt.WrapMode.TRUNCATE_END),          # at most 10 wide; cut with an ellipsis
    tfmt.Column("Stock", formatter=tfmt.FormatCommas(), cell_halign=tfmt.ColumnAlignment.AlignRight),
    tfmt.Column("Price", formatter=lambda price: f"${price:,.2f}",              # any callable: value -> text
                cell_halign=tfmt.ColumnAlignment.AlignRight, header_halign=tfmt.ColumnAlignment.AlignRight),
    tfmt.Column("Notes", width=28, wrap_mode=tfmt.WrapMode.WRAP_WITH_INDENT, wrap_prefix="  "),
]
print("--- widths, truncation, wrapping with an indent, right alignment, formatters")
print(tfmt.generate_table(rows, columns))

# --- every wrap mode on the same text.
text = [("The quick brown fox jumps over the lazy dog",) * 6]
modes = [tfmt.Column(mode.name, width=14, wrap_mode=mode, wrap_prefix="> ") for mode in tfmt.WrapMode]
print("--- the six wrap modes at width 14")
print(tfmt.generate_table(text, modes))

# --- vertical alignment and padding. Multi-line headers are split into lines.
print("--- vertical alignment, cell padding, and a header with a line break")
print(tfmt.generate_table([("top", "middle", "bottom", "one\ntwo\nthree")], [
    tfmt.Column("Top", cell_valign=tfmt.ColumnAlignment.AlignTop),
    tfmt.Column("Centre", cell_valign=tfmt.ColumnAlignment.AlignCenter, cell_halign=tfmt.ColumnAlignment.AlignCenter),
    tfmt.Column("Bottom", cell_valign=tfmt.ColumnAlignment.AlignBottom, cell_padding=3),
    tfmt.Column("Three\nlines"),
]))

# --- minimum width, and a width for the whole table at once through the table's style.
table = tfmt.ingest(rows, ["Item", tfmt.Column("Stock", min_width=12), "Price", "Notes"])
table.style = tfmt.Style(max_width=20, cell_halign=tfmt.ColumnAlignment.AlignCenter)  # applies to every column
print("--- a table-wide style: no column wider than 20, everything centred; one column at least 12 wide")
print(table.render())

# --- per-row options: wrap a row in tfmt.Row to colour it.
print("--- tfmt.Row(..., text_color=...) colours one row")
print(tfmt.generate_table([tfmt.Row("ok", 200, text_color=GREEN), ("plain", 204), tfmt.Row("failed", 500, text_color=RED)],
                          ["Status", "Code"]))

# --- or decide per row with a function.
def tagger(row):
    return {tfmt.TableFormatter.ROW_OPT_TEXT_COLOR: RED} if row[1] >= 500 else None


print("--- row_tagger=function decides each row's options from the row itself")
print(tfmt.generate_table([("ok", 200), ("failed", 500)], ["Status", "Code"], row_tagger=tagger))

# --- per-cell options live on the table model: any cell can carry its own style or formatter.
table = tfmt.ingest([("north", 21.5), ("south", 39.9), ("east", 18.0)], ["Sensor", "Celsius"])
for row in table.rows:
    cell = row.cell(table.columns[1])
    if cell.value > 35:
        cell.style = tfmt.Style(text_color=RED, cell_halign=tfmt.ColumnAlignment.AlignRight)
        cell.formatter = lambda value: f"{value} !!"
print("--- one cell with its own colour, alignment and formatter")
print(table.render())

# Precedence, most specific first: cell > row > column > table > built-in defaults.
table = tfmt.ingest([("a", "b"), ("c", "d")], ["One", tfmt.Column("Two", cell_halign=tfmt.ColumnAlignment.AlignRight)])
table.style = tfmt.Style(cell_halign=tfmt.ColumnAlignment.AlignCenter, min_width=9)
table.rows[1].style = tfmt.Style(text_color=BOLD)
print("--- precedence: the table centres, column Two overrides with right; row 2 is bold")
print(table.render())
