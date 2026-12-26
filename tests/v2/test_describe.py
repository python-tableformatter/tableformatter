"""Classes that describe their own columns: standard metadata and tableformatter annotations."""
import dataclasses
import enum
from typing import Annotated, NamedTuple

import pytest

import tableformatter as tf
from tableformatter import describe

GRID = tf.FancyGrid()


def headers(table):
    return [c.header for c in table.columns]


def values(table):
    return [[r.cell(c).value for c in table.columns] for r in table.rows]


def text(table):
    return tf.BuiltinRenderer(grid=GRID).render(table)


# --- standard signals

@dataclasses.dataclass
class Account:
    name: str
    password: str = dataclasses.field(repr=False, default="secret")
    balance: int = 0


def test_dataclass_repr_false_hides_a_column():
    assert headers(tf.ingest([Account("a")])) == ["name", "balance"]
    assert headers(tf.ingest([Account("a")], standard_signals=False)) == ["name", "password", "balance"]
    assert values(tf.ingest([Account("a")], columns=["name", "password"])) == [["a", "secret"]]


def test_attrs_repr_false_and_metadata():
    attr = pytest.importorskip("attr")

    @attr.s(auto_attribs=True)
    class A:
        shown: int
        hidden: int = attr.ib(default=0, repr=False)
        sized: int = attr.ib(default=5, metadata={
            "tableformatter": {"header": "Size", "align": tf.ColumnAlignment.AlignRight}})

    t = tf.ingest([A(1)])
    assert headers(t) == ["shown", "Size"]
    assert t.columns[1].style.cell_halign == tf.ColumnAlignment.AlignRight


def test_pydantic_signals():
    pydantic = pytest.importorskip("pydantic")

    class M(pydantic.BaseModel):
        ident: int = pydantic.Field(title="ID", description="The identifier")
        secret: str = pydantic.Field(default="s", repr=False)
        internal: str = pydantic.Field(default="i", exclude=True)
        size: int = pydantic.Field(default=2048, json_schema_extra={"tableformatter": {"formatter": tf.FormatBytes()}})

        @pydantic.computed_field
        @property
        def double(self) -> int:
            return self.ident * 2

    t = tf.ingest([M(ident=4)])
    assert headers(t) == ["ID", "size", "double"] and t.columns[0].description == "The identifier"
    assert values(t)[0][2] == 8 and "2.00 KB" in text(t)
    assert headers(tf.ingest([M(ident=4)], standard_signals=False)) == ["ident", "secret", "internal", "size", "double"]


def test_plain_class_order_from_match_args_and_annotations():
    class Ordered:
        __match_args__ = ("second", "first")
        third: int

        def __init__(self):
            self.first, self.second, self.third, self.extra = 1, 2, 3, 4

    t = tf.ingest([Ordered()])
    assert headers(t) == ["second", "first", "third", "extra"] and values(t) == [[2, 1, 3, 4]]


def test_enum_values_show_their_name():
    class Level(enum.Enum):
        HIGH = 3

    assert "║ HIGH ║" in text(tf.ingest([{"l": Level.HIGH}]))


# --- tableformatter annotations

@dataclasses.dataclass
class File:
    name: Annotated[str, tf.Col("File name", width=10, wrap_mode=tf.WrapMode.TRUNCATE_END)]
    size: Annotated[int, tf.Col("Size", formatter=tf.FormatBytes(), align=tf.ColumnAlignment.AlignRight)]
    inode: Annotated[int, tf.Col(hidden=True)] = 0
    owner: str = dataclasses.field(default="root", metadata={"tableformatter": {"header": "Owner", "order": 0}})

    @property
    @tf.column("Kind")
    def kind(self):
        return "big" if self.size > 1024 else "small"

    @tf.column("Upper", align=tf.ColumnAlignment.AlignCenter)
    def upper(self):
        return self.name.upper()

    @property
    def unmarked(self):
        raise AssertionError("an unmarked property of a dataclass is not a column")

    def plain_method(self):
        raise AssertionError("never called")


def test_annotated_markers_metadata_and_marked_members():
    t = tf.ingest([File("a-very-long-file-name.txt", 4096)])
    assert headers(t) == ["Owner", "File name", "Size", "Kind", "Upper"]
    assert text(t) == ("╔═══════╤════════════╤═════════╤══════╤═══════════════════════════╗\n"
                       "║ Owner │ File name  │    Size │ Kind │           Upper           ║\n"
                       "╠═══════╪════════════╪═════════╪══════╪═══════════════════════════╣\n"
                       "║ root  │ a-very-lo… │ 4.00 KB │ big  │ A-VERY-LONG-FILE-NAME.TXT ║\n"
                       "╚═══════╧════════════╧═════════╧══════╧═══════════════════════════╝\n")


def test_annotations_can_be_turned_off():
    t = tf.ingest([File("n", 1)], annotations=False)
    assert headers(t) == ["name", "size", "inode", "owner"]


def test_annotated_on_namedtuple_and_plain_class():
    class NT(NamedTuple):
        a: Annotated[int, tf.Col("Alpha")]
        b: int = 2

    class Plain:
        label: Annotated[str, tf.Col("Label", order=1)]

        def __init__(self):
            self.other = 1
            self.label = "x"

    assert headers(tf.ingest([NT(1)])) == ["Alpha", "b"]
    assert headers(tf.ingest([Plain()])) == ["Label", "other"]


def test_annotated_marker_overrides_field_metadata():
    @dataclasses.dataclass
    class Both:
        v: Annotated[int, tf.Col("From Annotated")] = dataclasses.field(
            default=1, metadata={"tableformatter": {"header": "From metadata", "width": 7}})

    column = tf.ingest([Both()]).columns[0]
    assert column.header == "From Annotated" and column.style.max_width == 7


def test_column_decorator_forms():
    class C:
        @tf.column
        def bare(self):
            return 1

        @tf.column("Above")
        @property
        def above(self):
            return 2

    t = tf.ingest([C()])
    assert headers(t) == ["bare", "Above"] and values(t) == [[1, 2]]


def test_class_protocol_include_exclude_order_columns_and_row_colour():
    class Base:
        def __init__(self, n):
            self.a, self.b, self.c, self.n = "a", "b", "c", n

    class Excluding(Base):
        __tableformatter__ = {  # noqa: RUF012
            "exclude": ["b"], "order": ["n"], "columns": {"a": {"header": "A!"}}}

    class Including(Base):
        __tableformatter__ = {"include": ["c", "a"], "row": {"text_color": lambda item: "<R>" if item.n < 0 else None}}  # noqa: RUF012

    class Fixed(Base):
        __tableformatter__ = {"row": {"text_color": "<F>"}}  # noqa: RUF012

    assert headers(tf.ingest([Excluding(1)])) == ["n", "A!", "c"]
    t = tf.ingest([Including(1), Including(-1)])
    assert headers(t) == ["c", "a"] and [r.style.text_color for r in t.rows] == [None, "<R>"]
    assert tf.ingest([Fixed(1)]).rows[0].style.text_color == "<F>"
    assert tf.ingest([Fixed(1)], annotations=False).rows[0].style.text_color is None


def test_unresolvable_hints_do_not_break_guessing():
    @dataclasses.dataclass
    class Forward:
        a: "MissingType"  # noqa: F821
        b: int = 2

    t = tf.ingest([Forward(1)])
    assert headers(t) == ["a", "b"] and values(t) == [[1, 2]]


def test_named_columns_take_the_class_options():
    t = tf.ingest([File("n", 4096)], columns=["size", tf.Column("N", attrib="name", width=3)])
    assert headers(t) == ["size", "N"]
    assert "4.00 KB" in text(t) and t.columns[1].style.max_width == 3
    assert t.columns[0].style.cell_halign == tf.ColumnAlignment.AlignRight


def test_class_info_is_cached_and_columns_are_copies():
    first = tf.ingest([File("n", 1)])
    first.columns[0].header = "changed"
    assert tf.ingest([File("n", 1)]).columns[0].header == "Owner"
    assert describe.class_info(File) is describe.class_info(File)


def test_generate_table_named_columns_take_the_class_options():
    import dataclasses
    from typing import Annotated

    from tableformatter import compat

    @dataclasses.dataclass
    class Sized:
        label: str
        size: Annotated[int, tf.Col("Size", formatter=tf.FormatBytes())]

    out = compat.generate_table([Sized("a", 2048)], ["size", "label"], grid_style=tf.FancyGrid())
    assert out.splitlines()[1] == "║ size    │ label ║" and "2.00 KB" in out
    out = compat.generate_table([Sized("a", 2048)], [tf.Column("S", attrib="size")], grid_style=tf.FancyGrid())
    assert "2.00 KB" in out
