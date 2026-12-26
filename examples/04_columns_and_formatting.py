#!/usr/bin/env python
"""Columns: headers, widths, wrapping, alignment, formatters, and options for single rows and cells.

When the guess is close but not what you want, pass `columns`. A column is a header string, or a tf.Column with
options. Everything here works with tf.generate_table() (a string) and tf.ingest() (a Table).
"""
import tableformatter as tf

tf.set_default_grid(tf.FancyGrid())
GREEN, RED, BOLD = "\x1b[32m", "\x1b[31m", "\x1b[1m"

rows = [
    ("Widget", 1234567, 0.5, "A small part used in the assembly of larger parts, shipped in boxes of twelve"),
    ("Sprocket", 98, 12.25, "Toothed wheel"),
    ("Flux capacitor", 3, 1955.1121, "Requires 1.21 gigawatts"),
]

# --- headers only: one name per position.
print("--- header names")
print(tf.generate_table(rows, ["Item", "Stock", "Price", "Notes"]))

# --- widths, wrapping, alignment and formatters.
columns = [
    tf.Column("Item", width=10, wrap_mode=tf.WrapMode.TRUNCATE_END),          # at most 10 wide; cut with an ellipsis
    tf.Column("Stock", formatter=tf.FormatCommas(), cell_halign=tf.ColumnAlignment.AlignRight),
    tf.Column("Price", formatter=lambda price: f"${price:,.2f}",              # any callable: value -> text
              cell_halign=tf.ColumnAlignment.AlignRight, header_halign=tf.ColumnAlignment.AlignRight),
    tf.Column("Notes", width=28, wrap_mode=tf.WrapMode.WRAP_WITH_INDENT, wrap_prefix="  "),
]
print("--- widths, truncation, wrapping with an indent, right alignment, formatters")
print(tf.generate_table(rows, columns))

# --- every wrap mode on the same text.
text = [("The quick brown fox jumps over the lazy dog",) * 6]
modes = [tf.Column(mode.name, width=14, wrap_mode=mode, wrap_prefix="> ") for mode in tf.WrapMode]
print("--- the six wrap modes at width 14")
print(tf.generate_table(text, modes))

# --- vertical alignment and padding. Multi-line headers are split into lines.
print("--- vertical alignment, cell padding, and a header with a line break")
print(tf.generate_table([("top", "middle", "bottom", "one\ntwo\nthree")], [
    tf.Column("Top", cell_valign=tf.ColumnAlignment.AlignTop),
    tf.Column("Centre", cell_valign=tf.ColumnAlignment.AlignCenter, cell_halign=tf.ColumnAlignment.AlignCenter),
    tf.Column("Bottom", cell_valign=tf.ColumnAlignment.AlignBottom, cell_padding=3),
    tf.Column("Three\nlines"),
]))

# --- minimum width, and a width for the whole table at once through the table's style.
table = tf.ingest(rows, ["Item", tf.Column("Stock", min_width=12), "Price", "Notes"])
table.style = tf.Style(max_width=20, cell_halign=tf.ColumnAlignment.AlignCenter)  # applies to every column
print("--- a table-wide style: no column wider than 20, everything centred; one column at least 12 wide")
print(table.render())

# --- per-row options: wrap a row in tf.Row to colour it.
print("--- tf.Row(..., text_color=...) colours one row")
print(tf.generate_table([tf.Row("ok", 200, text_color=GREEN), ("plain", 204), tf.Row("failed", 500, text_color=RED)],
                        ["Status", "Code"]))

# --- or decide per row with a function.
def tagger(row):
    return {tf.TableFormatter.ROW_OPT_TEXT_COLOR: RED} if row[1] >= 500 else None


print("--- row_tagger=function decides each row's options from the row itself")
print(tf.generate_table([("ok", 200), ("failed", 500)], ["Status", "Code"], row_tagger=tagger))

# --- per-cell options live on the table model: any cell can carry its own style or formatter.
table = tf.ingest([("north", 21.5), ("south", 39.9), ("east", 18.0)], ["Sensor", "Celsius"])
for row in table.rows:
    cell = row.cell(table.columns[1])
    if cell.value > 35:
        cell.style = tf.Style(text_color=RED, cell_halign=tf.ColumnAlignment.AlignRight)
        cell.formatter = lambda value: f"{value} !!"
print("--- one cell with its own colour, alignment and formatter")
print(table.render())

# Precedence, most specific first: cell > row > column > table > built-in defaults.
table = tf.ingest([("a", "b"), ("c", "d")], ["One", tf.Column("Two", cell_halign=tf.ColumnAlignment.AlignRight)])
table.style = tf.Style(cell_halign=tf.ColumnAlignment.AlignCenter, min_width=9)
table.rows[1].style = tf.Style(text_color=BOLD)
print("--- precedence: the table centres, column Two overrides with right; row 2 is bold")
print(table.render())
