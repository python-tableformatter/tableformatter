#!/usr/bin/env python
"""Format values by their type, wherever they appear.

Order of choice for each cell: the cell's formatter, the column's formatter, the table's formatter for the
value's type, the global formatter for the type, then (for nested values) the nesting mode, then str().
A formatter registered for a class also serves its subclasses; the most specific class wins.
"""
import datetime
import decimal
import enum
import pathlib

import tableformatter as tf

tf.set_default_grid(tf.FancyGrid())


class Level(enum.Enum):
    LOW = 1
    HIGH = 2


events = [
    {"when": datetime.datetime(2026, 12, 24, 23, 59, 30), "level": Level.LOW, "cost": decimal.Decimal("1234.5"),
     "ok": True, "log": pathlib.PurePosixPath("/var/log/app/first.log"), "note": None},
    {"when": datetime.datetime(2026, 12, 25, 8, 5, 0), "level": Level.HIGH, "cost": decimal.Decimal("0.125"),
     "ok": False, "log": pathlib.PurePosixPath("/var/log/app/second.log"), "note": "retry"},
]

print("--- no formatters: str() of every value (an Enum shows its name; None is blank)")
print(tf.generate_table(events))

# --- global formatters: for every table from now on.
tf.register_formatter(datetime.datetime, lambda d: d.strftime("%d %b %H:%M"))
tf.register_formatter(decimal.Decimal, lambda d: f"{d:,.2f}")
tf.register_formatter(bool, lambda b: "yes" if b else "no")
tf.register_formatter(type(None), lambda _: "-")
tf.register_formatter(pathlib.PurePath, lambda p: p.name)   # serves PosixPath and WindowsPath too

print("--- after tf.register_formatter() for datetime, Decimal, bool, None and PurePath")
print(tf.generate_table(events))

# --- per-table formatters beat the global ones, for that table only.
table = tf.ingest(events)
table.formatters[datetime.datetime] = lambda d: d.date().isoformat()
table.formatters[Level] = lambda level: level.name.lower()
print("--- table.formatters[...] for this table only")
print(table.render())

# --- a column's own formatter beats every type formatter.
print("--- a column formatter wins over the type formatters")
print(tf.ingest(events, [tf.Column("when", formatter=lambda d: f"{d:%H:%M:%S}"), "level", "cost"]).render())
# (tf.generate_table() with columns keeps one 0.1.x habit: it shows Level.LOW, not LOW. Type formatters that you
# register apply there too; only the built-in Enum default is left out.)

# --- the most specific class wins.
tf.register_formatter(int, tf.FormatCommas())
print("--- int gets commas; bool is an int, but its own formatter is more specific")
print(tf.generate_table([(1234567, True), (89, False)], ["Count", "Flag"]))

# Remove them again (a KeyError if the type has no formatter).
for kind in (datetime.datetime, decimal.Decimal, bool, type(None), pathlib.PurePath, int):
    tf.unregister_formatter(kind)

print("--- after tf.unregister_formatter(): back to str()")
print(tf.generate_table([(1234567, True, None)], ["Count", "Flag", "Nothing"]))
