#!/usr/bin/env python
"""The table model: tfmt.ingest() gives a Table you can inspect and change before drawing it.

A Table has columns (tfmt.Column), rows (tfmt.Row) and cells (tfmt.Cell), a style, and a few switches. Renderers only
read it. Table.transpose() returns a new Table with rows and columns swapped.
"""
import collections

import tableformatter as tfmt

tfmt.set_default_grid(tfmt.FancyGrid())

servers = [
    {"name": "web-1", "cpus": 8, "memory": 16 * 1024 ** 3, "zone": "north"},
    {"name": "db-1", "cpus": 32, "memory": 256 * 1024 ** 3, "zone": "south"},
    {"name": "cache-1", "cpus": 4, "memory": 64 * 1024 ** 3, "zone": "north"},
]

table = tfmt.ingest(servers)
print("--- what ingest() found")
for column in table.columns:
    print(f"    column {column.header!r:10} accessor={column.accessor}")
print("    first row values:", [table.rows[0].cell(column).value for column in table.columns])
print("    the original item is kept on the row:", table.rows[0].item)

# --- change it: rename, format, reorder, drop, add.
name, cpus, memory, zone = table.columns
name.header = "Server"
memory.formatter = tfmt.FormatBytes()
memory.style.cell_halign = tfmt.ColumnAlignment.AlignRight
table.columns = [name, zone, memory]                     # reorder and drop 'cpus'
density = tfmt.Column("GB/CPU", obj_formatter=lambda item: f"{item['memory'] / 1024 ** 3 / item['cpus']:.1f}")
table.columns.append(tfmt.ingest(servers, [density]).columns[0])  # a computed column, bound by ingest()
table.rows.sort(key=lambda row: row.item["memory"])       # rows are a plain list
print("--- after editing the model")
print(table.render())

# --- switches.
table.show_header = False
print("--- table.show_header = False")
print(table.render())
table.show_header = None      # None means automatic: shown when any column has a header
table.row_header = True       # draw the first column as a header column
print("--- table.row_header = True")
print(table.render())
table.row_header = False

# --- transpose: one row per column. Formatters, alignment and row colours travel with their values.
print("--- table.transpose()")
print(table.transpose().render())

table.rows[0].style = tfmt.Style(text_color="\x1b[33m")
flipped = table.transpose()
print("--- a coloured row becomes a coloured column; transposing twice restores the shape")
print(flipped.render())
print("    shape:", len(table.columns), "x", len(table.rows), "->", len(flipped.columns), "x", len(flipped.rows))

# --- the 0.1.x spelling still works.
print("--- tfmt.generate_table(..., transpose=True)")
print(tfmt.generate_table([("a", 1), ("b", 2), ("c", 3)], ["Letter", "Number"], transpose=True))

# --- one object is a table with one row; transposed, it reads as one line per field.
Server = collections.namedtuple("Server", "name cpus zone")
print("--- one object, and the same transposed")
print(tfmt.ingest(Server("db-1", 32, "south")).render())
print(tfmt.ingest(Server("db-1", 32, "south")).transpose().render())

# --- render with another renderer, grid or palette without touching the table.
print("--- the same table through three renderers")
print(table.render(tfmt.BuiltinRenderer(grid=tfmt.SparseGrid())))
print(table.render(tfmt.BuiltinRenderer(grid=tfmt.InnerGrid())))
print(table.render(tfmt.BuiltinRenderer(grid=tfmt.FancyGrid(), width=34)))
