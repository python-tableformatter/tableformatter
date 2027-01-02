#!/usr/bin/env python
"""Values that are themselves containers: show as text, flatten into columns, or draw a table inside the cell.

    nesting="str"      the default: str() of the value
    nesting="flatten"  the value's fields become columns named parent.child
    nesting="nested"   the value is drawn as a table inside its cell

Set it on a column, in a class annotation, or for a whole table with table.nesting_depth.
"""
import dataclasses

import tableformatter as tfmt

tfmt.set_default_grid(tfmt.FancyGrid())


@dataclasses.dataclass
class Address:
    city: str
    zip: str


@dataclasses.dataclass
class Person:
    name: str
    address: Address
    tags: list


people = [Person("Ann", Address("Oslo", "0150"), ["admin", "ops"]), Person("Bo", Address("Rome", "00100"), [])]

print("--- default: nested values as text")
print(tfmt.generate_table(people))

print("--- tfmt.Column('address', nesting='flatten'): the fields become columns")
print(tfmt.generate_table(people, ["name", tfmt.Column("address", nesting="flatten"), "tags"]))

print("--- tfmt.Column('address', nesting='nested'): a table inside the cell")
print(tfmt.generate_table(people, ["name", tfmt.Column("address", nesting=tfmt.Nesting.NESTED), "tags"]))

# --- for a whole table: nest every container value down to a depth. Lists of plain values stay as text.
order = [
    {"id": 1001, "customer": {"name": "Ann", "tier": "gold"},
     "items": [{"sku": "W-1", "qty": 2, "price": 9.5}, {"sku": "S-9", "qty": 1, "price": 120.0}]},
    {"id": 1002, "customer": {"name": "Bo", "tier": "basic"},
     "items": [{"sku": "W-1", "qty": 12, "price": 9.5}]},
]
table = tfmt.ingest(order)
table.nesting_depth = 1
print("--- table.nesting_depth = 1 on JSON-like data: dicts and lists of dicts become inner tables")
print(table.render())

# --- flatten after the fact, one level per call. Table.flatten() returns the new columns.
table = tfmt.ingest(order)
table.flatten(table.columns[1])
print("--- table.flatten(column) on 'customer'")
print(table.render())

# --- depth is a bound: below it, values are text. A value that contains itself is drawn as a table once, and
# as text where it appears inside itself.
config = {"name": "root", "limits": {"cpu": 4, "memory": {"soft": "1G", "hard": "2G"}}}
config["self"] = config
for depth in (0, 1, 2):
    table = tfmt.ingest([config])
    table.nesting_depth = depth
    print(f"--- a self-referencing dict at nesting_depth = {depth}")
    print(table.render())

# --- a formatter always wins over nesting: a type formatter turns the value into text first.
table = tfmt.ingest(people)
table.nesting_depth = 1
table.formatters[Address] = lambda a: f"{a.city} ({a.zip})"
print("--- nesting_depth = 1, but Address has a type formatter")
print(table.render())


# --- a class can ask for flattening itself.
@dataclasses.dataclass
class Shipment:
    ident: int
    ship_to: Address = dataclasses.field(metadata={"tableformatter": {"nesting": "flatten", "header": "to"}})


print("--- a field annotated with nesting='flatten'")
print(tfmt.generate_table([Shipment(1, Address("Oslo", "0150")), Shipment(2, Address("Rome", "00100"))]))

# --- missing and None nested values are blanks.
print("--- flattening when some rows lack the value")
print(tfmt.generate_table([{"id": 1, "geo": {"lat": 59.9, "lon": 10.7}}, {"id": 2, "geo": None}, {"id": 3}],
                          ["id", tfmt.Column("geo", nesting="flatten")]))
