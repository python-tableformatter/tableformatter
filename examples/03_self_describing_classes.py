#!/usr/bin/env python
"""Classes can say how they should look in a table, once, at their definition.

Three ways to attach column options to a field, plus a class-level attribute:

1. typing.Annotated with tfmt.Col(...)
2. field metadata under the key "tableformatter" (a plain dict: the class's module need not import tableformatter)
3. @tfmt.column on a property or a no-argument method
4. __tableformatter__ on the class: which columns, in what order, and row colours

tableformatter also reads what dataclasses, attrs and pydantic already say about a field (repr=False, title...).
"""
import dataclasses
from typing import Annotated, ClassVar

import tableformatter as tfmt

tfmt.set_default_grid(tfmt.FancyGrid())
RED = "\x1b[31m"  # any escape sequence works as a colour; tfmt.TableColors.TEXT_COLOR_RED is one when colours are on


@dataclasses.dataclass
class File:
    # 1. Annotated: a header, a formatter and an alignment for this field.
    name: Annotated[str, tfmt.Col("File name", width=16, wrap_mode=tfmt.WrapMode.TRUNCATE_MIDDLE)]
    size: Annotated[int, tfmt.Col("Size", formatter=tfmt.FormatBytes(), align=tfmt.ColumnAlignment.AlignRight)]

    # 2. Field metadata: the same options as a plain dict.
    owner: str = dataclasses.field(default="root", metadata={"tableformatter": {"header": "Owner"}})

    # A standard signal: repr=False hides a field from tables as it does from repr().
    checksum: str = dataclasses.field(default="9f86d081", repr=False)

    # hidden=True hides a field for tables only.
    inode: Annotated[int, tfmt.Col(hidden=True)] = 0

    # 3. A property or a no-argument method becomes a column when marked with @tfmt.column.
    @property
    @tfmt.column("Kind")
    def kind(self):
        return self.name.rsplit(".", 1)[-1] if "." in self.name else "-"

    @tfmt.column("Big?", align=tfmt.ColumnAlignment.AlignCenter)
    def is_big(self):
        return "yes" if self.size > 1024 * 1024 else ""


files = [File("annual-report-2026-final-v3.pdf", 3_400_000), File("notes.txt", 812, owner="eric")]

print("--- the class describes its own columns")
print(tfmt.generate_table(files))

print("--- annotations=False and standard_signals=False show the raw fields")
print(tfmt.ingest(files, annotations=False, standard_signals=False).render())

print("--- naming a hidden field at the call shows it; class options still apply to named fields")
print(tfmt.generate_table(files, columns=["name", "size", "checksum"]))


# 4. __tableformatter__: a plain dict on the class (ClassVar keeps dataclasses and linters happy).
class Task:
    __tableformatter__: ClassVar[dict] = {
        "order": ["title"],                      # these first; the rest follow in their usual order
        "exclude": ["internal_id"],              # never a column
        "columns": {"hours": {"header": "Hours", "align": tfmt.ColumnAlignment.AlignRight}},
        "row": {"text_color": lambda task: RED if task.late else None},  # a colour, fixed or chosen per row
    }

    def __init__(self, internal_id, hours, title, late=False):
        self.internal_id = internal_id
        self.hours = hours
        self.title = title
        self.late = late


print("--- __tableformatter__: order, exclude, per-column options, and a row colour chosen per item (late = red)")
print(tfmt.generate_table([Task(1, 3, "Write docs"), Task(2, 12, "Ship 2.0", late=True)]))

# include: only these columns, in this order.
class Brief(Task):
    __tableformatter__: ClassVar[dict] = {"include": ["title", "late"]}


print("--- __tableformatter__ = {'include': [...]}")
print(tfmt.generate_table([Brief(1, 3, "Write docs"), Brief(2, 12, "Ship 2.0", late=True)]))

# pydantic: title, description, repr=False, exclude=True and computed fields are read too.
try:
    import pydantic
except ImportError:
    print("(pydantic is not installed; skipping it)")
else:
    class Account(pydantic.BaseModel):
        ident: int = pydantic.Field(title="ID", description="Primary key")
        email: str
        password_hash: str = pydantic.Field(default="x", repr=False)
        quota: int = pydantic.Field(default=5 * 1024 ** 3, json_schema_extra={
            "tableformatter": {"header": "Quota", "formatter": tfmt.FormatBytes()}})

        @pydantic.computed_field
        @property
        def domain(self) -> str:
            return self.email.split("@")[1]

    table = tfmt.ingest([Account(ident=1, email="ann@example.com"), Account(ident=2, email="bo@example.org")])
    print("--- pydantic: title -> header, repr=False hidden, computed fields included")
    print(table.render())
    print("    the description is kept on the column:", repr(table.columns[0].description))
