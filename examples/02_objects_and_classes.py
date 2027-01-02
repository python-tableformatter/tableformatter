#!/usr/bin/env python
"""Tables from objects: dataclasses, attrs classes, pydantic models, NamedTuples and plain classes.

tableformatter reads the fields a class declares, in declared order. For plain classes it shows public
instance attributes and then properties. It never calls a method while guessing.
"""
import dataclasses
import enum
from typing import NamedTuple

import tableformatter as tfmt

tfmt.set_default_grid(tfmt.FancyGrid())


class Status(enum.Enum):
    ACTIVE = 1
    RETIRED = 2


# --- dataclass: fields in declared order. Enum values show their name.
@dataclasses.dataclass
class Server:
    name: str
    cpus: int
    status: Status = Status.ACTIVE


print("--- dataclasses")
print(tfmt.generate_table([Server("web-1", 8), Server("db-1", 32, Status.RETIRED)]))


# --- NamedTuple
class Reading(NamedTuple):
    sensor: str
    celsius: float


print("--- NamedTuples")
print(tfmt.generate_table([Reading("north", 21.5), Reading("south", 24.0)]))


# --- a plain class: public attributes, then properties. `_secret` and the method are left alone.
class Rectangle:
    def __init__(self, width, height):
        self.width = width
        self.height = height
        self._secret = "not shown"

    @property
    def area(self):
        return self.width * self.height

    def describe(self):
        raise RuntimeError("guessing never calls methods, so this never runs")


print("--- a plain class (attributes, then properties)")
print(tfmt.generate_table([Rectangle(2, 3), Rectangle(10, 4)]))
print("--- the same with properties=False")
print(tfmt.ingest([Rectangle(2, 3), Rectangle(10, 4)], properties=False).render())


# --- __slots__
class Pixel:
    __slots__ = ("r", "g", "b")

    def __init__(self, r, g, b):
        self.r, self.g, self.b = r, g, b


print("--- a class with __slots__")
print(tfmt.generate_table([Pixel(255, 128, 0), Pixel(0, 0, 0)]))

# --- attrs and pydantic, when installed. They are detected without being imported by tableformatter.
try:
    import attr
    import pydantic
except ImportError:
    print("(attrs and pydantic are not installed; skipping them)")
else:
    @attr.s(auto_attribs=True)
    class Package:
        name: str
        version: str = "1.0"

    class User(pydantic.BaseModel):
        name: str
        email: str
        admin: bool = False

    print("--- attrs classes")
    print(tfmt.generate_table([Package("requests", "2.32"), Package("wcwidth")]))
    print("--- pydantic models")
    print(tfmt.generate_table([User(name="Ann", email="ann@example.com"), User(name="Bo", email="bo@example.com", admin=True)]))

# --- a dict of objects: the key is the first column, drawn as a header column.
print("--- a dict of dataclasses")
print(tfmt.generate_table({"front": Server("web-1", 8), "back": Server("db-1", 32)}))

# --- choosing columns by name: a plain name selects that attribute (or dict key).
print("--- columns=['name', 'cpus'] picks attributes by name, in that order")
print(tfmt.generate_table([Server("web-1", 8), Server("db-1", 32)], columns=["cpus", "name"]))

# --- a header that differs from the attribute, and a method called because you named it.
print("--- tfmt.Column('Header', attrib='name'); naming a method as attrib calls it")
print(tfmt.generate_table([Rectangle(2, 3)], columns=[
    tfmt.Column("W", attrib="width"),
    tfmt.Column("H", attrib="height"),
    tfmt.Column("Area", attrib="area"),
    tfmt.Column("Ratio", obj_formatter=lambda r: f"{r.width / r.height:.2f}"),  # computed from the whole row object
]))
