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

import tableformatter as tfmt

tfmt.set_default_grid(tfmt.FancyGrid())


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
print(tfmt.generate_table(events))

# --- global formatters: for every table from now on.
tfmt.register_formatter(datetime.datetime, lambda d: d.strftime("%d %b %H:%M"))
tfmt.register_formatter(decimal.Decimal, lambda d: f"{d:,.2f}")
tfmt.register_formatter(bool, lambda b: "yes" if b else "no")
tfmt.register_formatter(type(None), lambda _: "-")
tfmt.register_formatter(pathlib.PurePath, lambda p: p.name)   # serves PosixPath and WindowsPath too

print("--- after tfmt.register_formatter() for datetime, Decimal, bool, None and PurePath")
print(tfmt.generate_table(events))

# --- per-table formatters beat the global ones, for that table only.
table = tfmt.ingest(events)
table.formatters[datetime.datetime] = lambda d: d.date().isoformat()
table.formatters[Level] = lambda level: level.name.lower()
print("--- table.formatters[...] for this table only")
print(table.render())

# --- a column's own formatter beats every type formatter.
print("--- a column formatter wins over the type formatters")
print(tfmt.ingest(events, [tfmt.Column("when", formatter=lambda d: f"{d:%H:%M:%S}"), "level", "cost"]).render())
# (tfmt.generate_table() with columns keeps one 0.1.x habit: it shows Level.LOW, not LOW. Type formatters that you
# register apply there too; only the built-in Enum default is left out.)

# --- the most specific class wins.
tfmt.register_formatter(int, tfmt.FormatCommas())
print("--- int gets commas; bool is an int, but its own formatter is more specific")
print(tfmt.generate_table([(1234567, True), (89, False)], ["Count", "Flag"]))

# Remove them again (a KeyError if the type has no formatter).
for kind in (datetime.datetime, decimal.Decimal, bool, type(None), pathlib.PurePath, int):
    tfmt.unregister_formatter(kind)

print("--- after tfmt.unregister_formatter(): back to str()")
print(tfmt.generate_table([(1234567, True, None)], ["Count", "Flag", "Nothing"]))
