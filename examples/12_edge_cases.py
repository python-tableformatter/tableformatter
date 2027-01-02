#!/usr/bin/env python
"""Awkward input, and what tableformatter does with it. Nothing here raises an exception.

Each case prints the input and the table. The rule behind them: guessing must be safe (it never calls your
methods, and a property that fails is a blank), and one odd row must not spoil the table.
"""
import collections
import dataclasses

import tableformatter as tfmt

tfmt.set_default_grid(tfmt.FancyGrid())


def show(title, data, **options):
    print(f"--- {title}")
    out = tfmt.ingest(data, **options).render()
    print(out if out else "(nothing is drawn)\n")


# --- nothing at all.
show("an empty list", [])
show("an empty dict", {})
show("an empty list with columns: the header alone", [], columns=["A", "B"])
show("None", None)

# --- ragged rows: short rows are padded with blanks; the longest row sets the number of columns.
show("rows of different lengths", [(1,), (1, 2, 3), (1, 2)])
show("more headers than values, and fewer", [(1, 2), (3, 4)], columns=["A", "B", "C"])

# --- dicts with different keys, in first-seen order; non-string and odd keys.
show("dicts with different keys", [{"a": 1}, {"b": 2, "a": 3}, {"c": 4}])
show("keys that are not strings", [{1: "one", (2, 3): "tuple key", None: "none key"}])

# --- None, empty strings, booleans, zero: None is blank; everything else is shown.
show("None, '', False and 0", [(None, "", False, 0)], columns=["None", "empty", "False", "zero"])

# --- strings are never split; bytes neither.
show("a single string", "just one value")
show("strings and bytes as rows", ["text", b"bytes"])

# --- line breaks, tabs and very long words.
show("line breaks and tabs inside values", [("two\nlines", "a\ttab"), ("one", "x")], columns=["Lines", "Tab"])
show("a long word in a narrow column is broken", [("Pneumonoultramicroscopicsilicovolcanoconiosis", 1)],
     columns=[tfmt.Column("Word", width=12), "N"])


# --- objects that misbehave.
class Moody:
    def __init__(self, name):
        self.name = name

    @property
    def fine(self):
        return self.name.upper()

    @property
    def broken(self):
        raise RuntimeError("this property always fails")

    def dangerous(self):
        raise SystemError("guessing never calls methods")


show("a property that raises is a blank cell; methods are never called", [Moody("a"), Moody("b")])


class Anything:
    """Answers every attribute name. Guessing does not ask it for names it did not declare."""

    def __init__(self):
        self.real = 1

    def __getattr__(self, name):
        return f"<{name}>"


show("an object whose __getattr__ answers everything", [Anything()])


class Bare:
    def __repr__(self):
        return "<a Bare object>"


show("objects with no fields are shown as their text", [Bare(), 3 + 4j, ..., ValueError("bad value", 42)])

# --- mixed kinds of rows in one table.
Point = collections.namedtuple("Point", "x y")


@dataclasses.dataclass
class Circle:
    x: int
    y: int
    radius: float


show("dicts, namedtuples, dataclasses, tuples and plain values together",
     [{"x": 1, "y": 2}, Point(3, 4), Circle(5, 6, 1.5), (7, 8), "loose text", 99])

# --- a column name that only some rows have.
show("named columns over mixed rows: missing means blank", [{"x": 1}, Point(3, 4), Circle(5, 6, 1.5)],
     columns=["y", "x", "radius"])
# A namedtuple is read by name only when every name given is one of its fields. Otherwise the names are taken
# as labels for its positions, as they are for a plain tuple:
show("names that are not all fields of a namedtuple label its positions", [Point(3, 4)], columns=["x", "height"])

# --- names that look like methods of the row type stay positional labels.
show("headers 'count' and 'index' over tuples are just headers", [(1, 2), (3, 4)], columns=["count", "index"])

# --- sets and other unordered or one-shot containers.
show("a frozenset of tuples (order is the set's own)", frozenset({(1, "a")}))
show("an iterator, read once", iter([("x", 1), ("y", 2)]))
show("dict views", {"a": 1, "b": 2}.items())

# --- deep and self-referencing data stays bounded.
loop = []
loop.append(loop)
show("a list that contains itself", [loop])
deep = {"level": 1, "next": {"level": 2, "next": {"level": 3, "next": {"level": 4}}}}
table = tfmt.ingest(deep)
table.nesting_depth = 2
print("--- four levels of dicts at nesting_depth = 2: two inner tables, then text")
print(table.render())

# --- classes and exceptions as data.
show("an exception", ValueError("bad value", 42))
show("a list of types", [int, str, Circle])

# --- many columns.
show("a wide row", [tuple(range(30))])

# --- colour edge cases: an empty colour is ignored; a colour on an empty cell prints nothing.
show("a row colour on a row with an empty cell", [tfmt.Row("text", "", None, text_color="\x1b[35m")],
     columns=["A", "B", "C"])

# --- duplicate headers are allowed: columns are told apart by position, not by header.
show("duplicate headers", [(1, 2, 3)], columns=["N", "N", "N"])

# --- transposing awkward tables.
print("--- transposing a table with no header, and an empty one")
print(tfmt.ingest([(1, 2), (3, 4)]).transpose().render())
print(repr(tfmt.ingest([]).transpose().render()))

# --- what does raise: mistakes in the call, with a message that says what to do.
for label, call in [
    ("a 0.1.x option tuple given to ingest()", lambda: tfmt.ingest([(1,)], columns=[("A", {"col.width": 5})])),
    ("an unknown nesting mode", lambda: tfmt.Column("x", nesting="sideways")),
    ("an unknown column name in TableFormatter", lambda: tfmt.TableFormatter(["A"]).set_formatter("B", str)),
    ("stream(sample=0)", lambda: next(tfmt.stream([], sample=0))),
]:
    try:
        call()
    except Exception as error:
        print(f"--- {label} raises {type(error).__name__}: {error}")
