"""Guessing rows and columns from data with no configuration."""
import collections
import dataclasses
import datetime
import enum
import typing

import pytest

import tableformatter as tfmt

GRID = tfmt.FancyGrid()


def headers(table):
    return [c.header for c in table.columns]


def values(table):
    return [[r.cell(c).value for c in table.columns] for r in table.rows]


def blanked(table):
    return [[None if v is tfmt.MISSING else v for v in row] for row in values(table)]


@dataclasses.dataclass
class Point:
    x: int
    y: int


class Pair(typing.NamedTuple):
    left: str
    right: str


class Plain:
    def __init__(self, name, size):
        self.name = name
        self.size = size
        self._private = "hidden"

    @property
    def double(self):
        return self.size * 2

    def method(self):
        raise AssertionError("guessing must never call a method")


class Slotted:
    __slots__ = ("_c", "a", "b")

    def __init__(self):
        self.a, self.b, self._c = 1, 2, 3


class Colour(enum.Enum):
    RED = 1


def test_list_of_dicts_uses_keys_as_headers():
    t = tfmt.ingest([{"a": 1, "b": 2}, {"a": 3, "c": 4}])
    assert headers(t) == ["a", "b", "c"]
    assert blanked(t) == [[1, 2, None], [3, None, 4]]
    assert "║ 3 │   │ 4 ║" in t.render(tfmt.BuiltinRenderer(grid=GRID))


def test_dict_with_non_string_keys():
    t = tfmt.ingest([{1: "one", (2, 3): "pair"}])
    assert headers(t) == ["1", "(2, 3)"] and values(t) == [["one", "pair"]]


def test_list_of_dataclasses_and_namedtuples():
    assert headers(tfmt.ingest([Point(1, 2), Point(3, 4)])) == ["x", "y"]
    t = tfmt.ingest([Pair("a", "b")])
    assert headers(t) == ["left", "right"] and values(t) == [["a", "b"]]
    collected = collections.namedtuple("collected", "p q")
    assert headers(tfmt.ingest([collected(1, 2)])) == ["p", "q"]


def test_plain_objects_attributes_then_properties_never_methods():
    t = tfmt.ingest([Plain("n", 2)])
    assert headers(t) == ["name", "size", "double"] and values(t) == [["n", 2, 4]]
    assert headers(tfmt.ingest([Plain("n", 2)], properties=False)) == ["name", "size"]


def test_slots_objects():
    t = tfmt.ingest([Slotted()])
    assert headers(t) == ["a", "b"] and values(t) == [[1, 2]]


def test_scalars_are_one_value_column():
    t = tfmt.ingest(["abc", "de", 5, None, datetime.date(2026, 1, 2), Colour.RED])
    assert headers(t) == [None] and t.header_visible() is False
    out = t.render(tfmt.BuiltinRenderer(grid=GRID))
    assert "║ abc        ║" in out and "║ 2026-01-02 ║" in out and "║ RED        ║" in out


def test_sets_and_generators_are_rows():
    assert values(tfmt.ingest({("a", 1)})) == [["a", 1]]
    assert values(tfmt.ingest(x for x in [(1, 2), (3, 4)])) == [[1, 2], [3, 4]]


def test_dict_of_scalars_is_key_value_rows():
    t = tfmt.ingest({"name": "widget", "size": 3})
    assert values(t) == [["name", "widget"], ["size", 3]]
    assert t.header_visible() is False and t.row_header is True
    assert t.render(tfmt.BuiltinRenderer(grid=GRID)) == ("╔══════╦════════╗\n"
                                                       "║ name ║ widget ║\n"
                                                       "╟──────╫────────╢\n"
                                                       "║ size ║ 3      ║\n"
                                                       "╚══════╩════════╝\n")


def test_dict_mixing_scalars_and_containers_is_key_value_rows():
    t = tfmt.ingest({"name": "widget", "tags": ["a", "b"], "maker": {"city": "Oslo"}})
    assert values(t) == [["name", "widget"], ["tags", ["a", "b"]], ["maker", {"city": "Oslo"}]]
    t.nesting_depth = 1
    assert "city ║ Oslo" in t.render(tfmt.BuiltinRenderer(grid=GRID))


def test_dict_of_strings_is_key_value_rows_not_characters():
    assert values(tfmt.ingest({"a": "xyz", "b": "pq"})) == [["a", "xyz"], ["b", "pq"]]


def test_dict_of_equal_lists_is_columns():
    t = tfmt.ingest({"a": [1, 2], "b": [3, 4]})
    assert headers(t) == ["a", "b"] and values(t) == [[1, 3], [2, 4]]


def test_dict_of_unequal_lists_is_a_row_per_key():
    t = tfmt.ingest({"a": [1, 2], "b": [3]})
    assert blanked(t) == [["a", 1, 2], ["b", 3, None]] and t.row_header is True


def test_dict_of_objects_and_dicts_has_the_key_first():
    t = tfmt.ingest({"p": Point(1, 2), "q": Point(3, 4)})
    assert headers(t) == [None, "x", "y"] and values(t) == [["p", 1, 2], ["q", 3, 4]]
    assert t.header_visible() is True and t.row_header is True
    t = tfmt.ingest({"u1": {"age": 3}, "u2": {"age": 4, "town": "X"}})
    assert headers(t) == [None, "age", "town"] and blanked(t) == [["u1", 3, None], ["u2", 4, "X"]]


def test_single_record_is_one_row():
    for record, expected in ((Point(1, 2), ["x", "y"]), (Pair("a", "b"), ["left", "right"])):
        t = tfmt.ingest(record)
        assert headers(t) == expected and len(t.rows) == 1
    t = tfmt.ingest(Plain("n", 1))
    assert headers(t) == ["name", "size", "double"] and len(t.rows) == 1
    assert values(tfmt.ingest("just text")) == [["just text"]]
    assert values(tfmt.ingest(42)) == [[42]]


def test_single_pydantic_model_is_one_row():
    pydantic = pytest.importorskip("pydantic")

    class Model(pydantic.BaseModel):
        a: int
        b: str

    t = tfmt.ingest(Model(a=1, b="x"))
    assert headers(t) == ["a", "b"] and values(t) == [[1, "x"]]


def test_attrs_and_pydantic_rows():
    attr = pytest.importorskip("attr")
    pydantic = pytest.importorskip("pydantic")

    @attr.s(auto_attribs=True)
    class A:
        one: int
        two: str = "t"

    class M(pydantic.BaseModel):
        one: int
        three: float = 0.5

    t = tfmt.ingest([A(1), M(one=2)])
    assert headers(t) == ["one", "two", "three"] and blanked(t) == [[1, "t", None], [2, None, 0.5]]


def test_mixed_rows_share_columns_by_name():
    t = tfmt.ingest([{"x": 1, "y": 2}, Point(3, 4), Plain("n", 5), "scalar", (7, 8)])
    assert headers(t) == ["x", "y", "name", "size", "double", None, None, None]
    assert blanked(t)[0][:2] == [1, 2] and blanked(t)[1][:2] == [3, 4]
    assert blanked(t)[3] == [None] * 5 + ["scalar", None, None]
    assert blanked(t)[4] == [None] * 6 + [7, 8]
    t.render()  # draws without error


def test_guessed_property_errors_are_blank():
    class Fragile:
        ok = 1

        def __init__(self):
            self.name = "n"

        @property
        def boom(self):
            raise RuntimeError("no")

    t = tfmt.ingest([Fragile()])
    assert headers(t) == ["name", "boom"] and blanked(t) == [["n", None]]
    assert "boom" in t.render()
    assert headers(tfmt.ingest([Fragile()], properties=False)) == ["name"]


def test_attribute_named_like_a_sequence_method_is_not_read_from_tuples():
    t = tfmt.ingest([{"count": 5, "index": 1}, (1, 2)])
    assert blanked(t) == [[5, 1, None, None], [None, None, 1, 2]]


def test_sample_limits_columns_and_freezes_widths():
    rows = [{"a": "12345678"}, {"a": "yy", "late": 1}, {"a": "a much longer value"}]
    t = tfmt.ingest(rows, sample=1)
    assert headers(t) == ["a"] and t.sample == 1
    assert t.render(tfmt.BuiltinRenderer(grid=GRID)) == ("╔══════════╗\n"
                                                       "║ a        ║\n"
                                                       "╠══════════╣\n"
                                                       "║ 12345678 ║\n"
                                                       "╟──────────╢\n"
                                                       "║ yy       ║\n"
                                                       "╟──────────╢\n"
                                                       "║ a much   ║\n"
                                                       "║ longer   ║\n"
                                                       "║ value    ║\n"
                                                       "╚══════════╝\n")


def test_sample_respects_truncation_mode():
    t = tfmt.ingest([("ab",), ("abcdefgh",)], columns=[tfmt.Column("H", wrap_mode=tfmt.WrapMode.TRUNCATE_HARD)], sample=1)
    assert t.render(tfmt.BuiltinRenderer(grid=GRID)).splitlines()[5] == "║ ab ║"


def test_sample_larger_than_the_data_changes_nothing():
    rows = [("a", "bbb"), ("cccc", "d")]
    assert tfmt.ingest(rows, sample=10).render() == tfmt.ingest(rows).render()


def test_column_names_select_keys_and_attributes():
    t = tfmt.ingest([{"b": 2, "a": 1}, Point(3, 4)], columns=["a", "x"])
    assert headers(t) == ["a", "x"] and blanked(t) == [[1, None], [None, 3]]


def test_column_names_are_positional_for_sequences_and_when_nothing_matches():
    assert values(tfmt.ingest([(1, 2)], columns=["a", "b"])) == [[1, 2]]
    t = tfmt.ingest([{"k": 1}, (5, 6)], columns=["First", "Second"])
    assert blanked(t) == [[None, None], [5, 6]]
    mixed = tfmt.ingest([{"a": 1, "b": 2}, (5, 6)], columns=["a", "b"])
    assert values(mixed) == [[1, 2], [5, 6]]


def test_column_objects_with_attrib_and_header():
    t = tfmt.ingest([{"key": 1}], columns=[tfmt.Column("Header", attrib="key")])
    assert headers(t) == ["Header"] and values(t) == [[1]]


def test_ingest_never_raises_for_odd_data():
    for data in (None, 5, object(), [object()], [[]], {}, [], iter(()), [None], {1, 2}):
        tfmt.ingest(data).render()


def test_generate_table_plain_names_select_attributes_of_objects_that_are_not_iterable():
    from tableformatter import compat

    class Plain:
        def __init__(self, a, b):
            self.a, self.b = a, b

    # compat.generate_table directly, without the 0.1.x comparison: 0.1.x raised an error on these rows.
    out = compat.generate_table([Plain(1, 2), Plain(3, 4)], ["b", "a", "nope"], grid_style=GRID)
    assert out.splitlines()[1] == "║ b │ a │ nope ║" and out.splitlines()[3] == "║ 2 │ 1 │      ║"


def test_mixed_rows_do_not_repeat_a_record_under_positional_columns():
    import collections

    Point = collections.namedtuple("Point", "x y")
    t = tfmt.ingest([{"x": 1, "y": 2}, Point(3, 4), (5, 6)])
    gap = tfmt.MISSING
    assert values(t) == [[1, 2, gap, gap], [3, 4, gap, gap], [gap, gap, 5, 6]]


def test_plain_values_fill_the_first_named_column():
    assert values(tfmt.ingest(["a", "b"], columns=["Name"])) == [["a"], ["b"]]
    assert values(tfmt.ingest([1, 2.5, None], columns=["N", "Other"])) == [[1, tfmt.MISSING], [2.5, tfmt.MISSING],
                                                                         [None, tfmt.MISSING]]
    assert values(tfmt.ingest([tfmt.Row("a")], columns=["Name"])) == [["a"]]
    assert values(tfmt.ingest([1, (2, 3)], columns=["A", "B"])) == [[1, tfmt.MISSING], [2, 3]]
    # guessed columns keep plain values and tuples apart
    assert values(tfmt.ingest([1, (2, 3)])) == [[1, tfmt.MISSING, tfmt.MISSING], [tfmt.MISSING, 2, 3]]


def test_a_record_that_is_not_a_sequence_is_read_by_name_only():
    import dataclasses

    @dataclasses.dataclass
    class Circle:
        x: int
        y: int

    t = tfmt.ingest([{"x": 1}, Circle(3, 4)], columns=["y", "radius", "x"])
    assert values(t) == [[tfmt.MISSING, tfmt.MISSING, 1], [4, tfmt.MISSING, 3]]


def test_objects_with_nothing_to_show_are_plain_values():
    class Bare:
        def __repr__(self):
            return "<bare>"

    error = ValueError("bad value", 42)
    assert values(tfmt.ingest(error)) == [[error]]
    assert "bad value" in tfmt.ingest(error).render()
    bare = Bare()
    assert values(tfmt.ingest([bare, 1])) == [[bare], [1]]

    class WithProperty:
        @property
        def shown(self):
            return 1

    assert headers(tfmt.ingest([WithProperty()])) == ["shown"]


def test_none_as_data_is_an_empty_table():
    assert tfmt.ingest(None).render() == "" and tfmt.ingest(None, columns=["A"]).rows == []
    assert values(tfmt.ingest([None])) == [[None]]
