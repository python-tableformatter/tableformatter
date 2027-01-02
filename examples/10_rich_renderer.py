#!/usr/bin/env python
"""Draw the same tables with Rich (https://github.com/Textualize/rich) instead of the built-in renderer.

Rich is optional:  pip install tableformatter[rich]

tableformatter does the part Rich leaves to you (working out rows and columns from your data, and formatting the
values); Rich does the drawing. `import tableformatter` never imports Rich.
"""
import dataclasses
import sys

import tableformatter as tfmt

try:
    import rich.box
    from rich.console import Console
except ImportError:
    print("Rich is not installed. Install it with: pip install tableformatter[rich]")
    sys.exit(0)


@dataclasses.dataclass
class Address:
    city: str
    zip: str


@dataclasses.dataclass
class Person:
    name: str
    balance: int
    address: Address


people = [Person("Ann", 1234567, Address("Oslo", "0150")), Person("Bo", -42, Address("Rome", "00100"))]

# --- a string, like any renderer: table.render(renderer) or generate_table(..., renderer=...).
print("--- tfmt.RichRenderer(): plain text by default")
print(tfmt.generate_table(people, renderer=tfmt.RichRenderer()))

# --- the table model carries over: headers, alignment, widths, truncation, formatters, row colours, nesting.
table = tfmt.ingest(people, [
    tfmt.Column("Name", attrib="name"),
    tfmt.Column("Balance", attrib="balance", formatter=tfmt.FormatCommas(), cell_halign=tfmt.ColumnAlignment.AlignRight),
    tfmt.Column("Address", attrib="address", nesting="nested"),
])
table.rows[1].style = tfmt.Style(text_color="\x1b[31m")       # an escape-sequence colour becomes a Rich style
print("--- formatters, right alignment, a nested table, a red row; box=rich.box.ROUNDED; color=True keeps colours")
print(table.render(tfmt.RichRenderer(box=rich.box.ROUNDED, color=True)))

# --- to_rich() gives the rich.table.Table itself, for your own Console, with any Rich options.
console = Console(width=60, force_terminal=False, legacy_windows=False)  # the same lines on every system
console.print(tfmt.to_rich(table, title="People", caption="drawn by your own Console", box=rich.box.SIMPLE_HEAVY))

# --- width: the renderer's, else the table's max_table_width.
wide = tfmt.ingest([{"id": 1, "text": "A long sentence that will not fit in a narrow table without wrapping."}])
print("--- RichRenderer(width=40)")
print(wide.render(tfmt.RichRenderer(width=40)))

# --- transposed tables and tables from any input work the same way.
print("--- a transposed table through Rich")
print(tfmt.ingest({"alice": {"age": 30, "city": "Oslo"}, "bob": {"age": 4, "city": "Rome"}}).transpose().render(
    tfmt.RichRenderer(box=rich.box.ASCII)))

# What Rich does not have, and so ignores: tableformatter's Grid classes (use Rich's `box`), the wrap indent
# prefix, truncating at the front or middle (the end is truncated), and `sample`.
