#!/usr/bin/env python
"""Code written for tableformatter 0.1.x keeps working in 1.0.

Everything below is the 0.1.x API, unchanged: generate_table(), Column, the (name, options) tuples with
TableFormatter.COL_OPT_* keys, Row objects, row taggers, object formatters, use_attribs, transpose, and the
TableFormatter class. The complete 0.1.x example programs are in examples/legacy_api/ and print what they
printed under 0.1.6.

What changed on purpose is listed in CHANGELOG.md. The one you are most likely to notice: with NO columns
given, rows that are dicts or objects are now read by their keys and attributes (0.1.x listed a dict's keys as
values, and failed on most objects).
"""
import tableformatter as tfmt
from tableformatter import generate_table


class MyRowObject:
    def __init__(self, field1, field2, field3, field4):
        self.field1 = field1
        self.field2 = field2
        self._field3 = field3
        self.field4 = field4

    def get_field3(self):
        return self._field3


def multiply(row_obj):
    return str(row_obj.get_field3() * row_obj.field4)


def high_low(row_obj):
    return {tfmt.TableFormatter.ROW_OPT_TEXT_COLOR: "\x1b[32m"} if row_obj.field4 > 50 else {}


rows = [MyRowObject("Longer text that will trigger the column wrapping", "A2", 5, 56),
        MyRowObject("B1", "B2\nB2\nB2", 23, 8),
        MyRowObject("C1", "C2", 4, 9)]

# --- tfmt.Column with attrib / obj_formatter, exactly as in the 0.1.x README.
columns = (tfmt.Column("First", width=20, attrib="field1"),
           tfmt.Column("Second", attrib="field2"),
           tfmt.Column("Num 1", width=3, attrib="get_field3"),          # a method named as attrib is called
           tfmt.Column("Num 2", attrib="field4"),
           tfmt.Column("Multiplied", obj_formatter=multiply))
print("--- Column objects with attrib and obj_formatter, a row tagger, FancyGrid")
print(generate_table(rows, columns, grid_style=tfmt.FancyGrid(), row_tagger=high_low))

# --- the older tuple form with option keys.
tuple_columns = (("First", {tfmt.TableFormatter.COL_OPT_WIDTH: 20, tfmt.TableFormatter.COL_OPT_ATTRIB_NAME: "field1"}),
                 ("Num 2", {tfmt.TableFormatter.COL_OPT_ATTRIB_NAME: "field4",
                            tfmt.TableFormatter.COL_OPT_FIELD_FORMATTER: tfmt.FormatCommas(),
                            tfmt.TableFormatter.COL_OPT_CELL_HALIGN: tfmt.ColumnAlignment.AlignRight}))
print("--- (name, {COL_OPT_...: value}) tuples")
print(generate_table(rows, tuple_columns, grid_style=tfmt.FancyGrid()))

# --- positional rows with a trailing options dict, and tfmt.Row.
print("--- tuples, tfmt.Row with text_color, transpose=True")
data = [("A1", "A2", 1), tfmt.Row("B1", "B2", 2, text_color="\x1b[33m"), ("C1", "C2", 3)]
print(generate_table(data, ["Col1", "Col2", "Num"], grid_style=tfmt.FancyGrid()))
print(generate_table(data, ["Col1", "Col2", "Num"], grid_style=tfmt.FancyGrid(), transpose=True))

# --- the TableFormatter class, with its setters.
formatter = tfmt.TableFormatter(["Col1", "Col2", "Num"], grid_style=tfmt.FancyGrid(), max_column_width=6,
                                default_header_horiz_align=tfmt.ColumnAlignment.AlignCenter)
formatter.set_formatter("Num", lambda n: f"#{n}")
formatter.set_cell_alignment(2, tfmt.ColumnAlignment.AlignRight)     # columns are named, or numbered from 0
print("--- tfmt.TableFormatter(...).generate_table(rows)")
print(formatter.generate_table([("a wide value", "A2", 1), ("B1", "B2", 22)]))

# --- new in 1.0, on the same call: a renderer, and plain names that select keys or attributes.
print("--- new: plain column names select attributes (0.1.x needed attrib= for this)")
print(generate_table(rows, ["field2", "field4"], grid_style=tfmt.FancyGrid()))
