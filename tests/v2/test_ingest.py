import pytest

import tableformatter as tfmt
from tableformatter.ingest import register_handler, register_inspector, unregister_handler, unregister_inspector
from tableformatter.ingest.handlers import Extracted
from tableformatter.model import MISSING, CallableAccessor, Column, IndexAccessor, PositionAccessor


def values(table):
    return [[r.cell(c).value for c in table.columns] for r in table.rows]


def test_list_of_tuples_positional_columns_no_header():
    t = tfmt.ingest([("a", 1), ("b", 2)])
    assert [c.accessor for c in t.columns] == [PositionAccessor(0), PositionAccessor(1)]
    assert values(t) == [["a", 1], ["b", 2]]
    assert t.header_visible() is False


def test_ragged_rows_union_positions():
    t = tfmt.ingest([(1, 2, 3), (4,)])
    assert len(t.columns) == 3
    assert values(t)[1] == [4, MISSING, MISSING]


def test_empty_input():
    assert tfmt.ingest([]).columns == [] and tfmt.ingest([]).rows == []
    t = tfmt.ingest([()])
    assert t.columns == [] and len(t.rows) == 1


def test_generator_consumed_once():
    calls = []

    def gen():
        for i in range(3):
            calls.append(i)
            yield (i,)

    assert values(tfmt.ingest(gen())) == [[0], [1], [2]]
    assert calls == [0, 1, 2]


def test_strings_are_values_not_rows_of_characters():
    assert values(tfmt.ingest("abc")) == [["abc"]]
    assert values(tfmt.ingest(["ab", "cd"])) == [["ab"], ["cd"]]


def test_explicit_columns_bind_positionally_and_are_not_mutated():
    mult = Column("M", accessor=CallableAccessor(lambda r: r[0] * r[1]))
    given = ["X", Column("Y"), mult]
    t = tfmt.ingest([(2, 3)], columns=given)
    assert [c.header for c in t.columns] == ["X", "Y", "M"]
    assert values(t) == [[2, 3, 6]]
    assert given[1].accessor is None
    assert t.columns[1].style is not given[1].style  # adjusting the table must not touch the caller's column
    assert t.header_visible() is True


def test_per_call_and_registered_handlers_take_precedence():
    class Pairs:
        def matches(self, data):
            return isinstance(data, range)

        def extract(self, data):
            return Extracted([(i, i * i) for i in data])

    assert values(tfmt.ingest(range(2), handlers=[Pairs()])) == [[0, 0], [1, 1]]
    pairs = Pairs()
    register_handler(pairs)
    try:
        assert values(tfmt.ingest(range(2))) == [[0, 0], [1, 1]]
    finally:
        unregister_handler(pairs)


def test_string_rows_with_explicit_columns_are_not_split_into_characters():
    t = tfmt.ingest(["ab", b"cd"], columns=["X", "Y"])
    assert values(t) == [["ab", MISSING], [b"cd", MISSING]]  # each string is one value, in the first column


def test_legacy_column_specs_get_a_clear_error():
    with pytest.raises(TypeError, match=r"tfmt\.Column"):
        tfmt.ingest([(1,)], columns=[("A", {"col.width": 5})])


class _Named:
    def __init__(self, columns):
        self.columns = columns

    def matches(self, data):
        return isinstance(data, frozenset)

    def extract(self, data):
        return Extracted([(1, 2)], self.columns)


def test_handler_can_supply_columns():
    named = _Named([Column("one", accessor=IndexAccessor(0)), Column("two", accessor=IndexAccessor(1))])
    t = tfmt.ingest(frozenset(), handlers=[named])
    assert [c.header for c in t.columns] == ["one", "two"]
    assert values(t) == [[1, 2]] and t.header_visible() is True


def test_explicit_columns_override_handler_columns():
    t = tfmt.ingest(frozenset(), ["A", "B"], handlers=[_Named([Column("one", accessor=IndexAccessor(0))])])
    assert [c.header for c in t.columns] == ["A", "B"] and values(t) == [[1, 2]]


def test_unregister_handler_and_inspector():
    class Never:
        def matches(self, data):
            return False

    h, i = Never(), Never()
    register_handler(h)
    register_inspector(i)
    unregister_handler(h)
    unregister_inspector(i)
    with pytest.raises(ValueError):
        unregister_handler(h)


def test_bare_string_columns_rejected():
    with pytest.raises(TypeError, match="single string"):
        tfmt.ingest([(1, 2, 3)], columns="abc")
