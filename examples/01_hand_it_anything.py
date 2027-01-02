#!/usr/bin/env python
"""Hand tableformatter almost any Python data and it works out a table.

No columns, no configuration: `tfmt.generate_table(data)` returns the table as a string. Each section below is one
shape of input and the table it becomes.
"""
import collections

import tableformatter as tfmt

tfmt.set_default_grid(tfmt.FancyGrid())  # plain box-drawing lines; the default grid shades alternate rows instead


def show(title, data, source=None):
    print(f"--- {title}")
    print(f"    {source or repr(data)}"[:110])
    print(tfmt.generate_table(data))


# Rows of plain values: positions become columns. There is nothing to name them, so there is no header.
show("a list of tuples", [("Alice", 30, "Oslo"), ("Bob", 4, "Rome")])

# Dicts: the keys are the headers. Rows need not have the same keys; a missing value is a blank cell.
show("a list of dicts", [{"name": "Alice", "age": 30}, {"name": "Bob", "city": "Rome"}])

# A dict of equal-length lists is a table by columns.
show("a dict of columns", {"name": ["Alice", "Bob"], "age": [30, 4]})

# A dict with plain values is a record: one row per key. The keys are drawn as a header column.
show("a dict of values", {"host": "db-1", "port": 5432, "ssl": True})

# A dict of dicts (or of objects): one row per key, the key first.
show("a dict of dicts", {"alice": {"age": 30, "city": "Oslo"}, "bob": {"age": 4, "city": "Rome"}})

# A dict of lists of different lengths cannot be columns, so each key is a row.
show("a dict of unequal lists", {"evens": [2, 4, 6], "primes": [2, 3, 5, 7]})

# Strings are values, never rows of characters.
show("a list of strings", ["alpha", "beta", "gamma"])

# Sets, generators and other one-shot iterables are read once.
show("a generator", ((n, n * n, n ** 3) for n in range(1, 4)), source="((n, n * n, n ** 3) for n in range(1, 4))")

# namedtuples carry their field names.
Point = collections.namedtuple("Point", "x y")
show("a list of namedtuples", [Point(1, 2), Point(3, 4)])

# Rows of different kinds can be mixed. Columns with the same name are shared.
show("mixed rows", [{"x": 1, "y": 2}, Point(3, 4), (5, 6), "just text"])

# One object on its own is a table with one row; one value is a table with one cell.
show("a single namedtuple", Point(7, 8))
show("a single value", 42)

# Other containers from the standard library.
show("a Counter", collections.Counter("mississippi"))
show("a deque of tuples", collections.deque([(1, "one"), (2, "two")]))

# pandas and numpy, when they are installed. tableformatter never imports them itself.
try:
    import numpy as np
    import pandas as pd
except ImportError:
    print("(numpy and pandas are not installed; skipping those shapes)")
else:
    show("a pandas DataFrame", pd.DataFrame({"name": ["Alice", "Bob"], "score": [9.5, 7.25]}))
    show("a numpy 2-D array", np.arange(6).reshape(2, 3))
    show("a numpy record array", np.rec.array([(1, 2.5, "a"), (2, 3.5, "b")],
                                              dtype=[("id", "i4"), ("value", "f4"), ("tag", "U4")]))

# tfmt.ingest() is the same guessing, but gives you the table model instead of a string (see 07_table_model.py).
table = tfmt.ingest([{"name": "Alice", "age": 30}])
print("--- tfmt.ingest() returns a Table:")
print("    headers:", [column.header for column in table.columns], " rows:", len(table.rows))
