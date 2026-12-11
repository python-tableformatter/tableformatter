import pytest

import tableformatter as tf
from tableformatter.ingest import register_handler, registry
from tableformatter.model import MISSING, CallableAccessor, Column, IndexAccessor


def values(table):
    return [[r.cell(c).value for c in table.columns] for r in table.rows]


def test_list_of_tuples_positional_columns_no_header():
    t = tf.ingest([("a", 1), ("b", 2)])
    assert [c.accessor for c in t.columns] == [IndexAccessor(0), IndexAccessor(1)]
    assert values(t) == [["a", 1], ["b", 2]]
    assert t.header_visible() is False


def test_ragged_rows_union_positions():
    t = tf.ingest([(1, 2, 3), (4,)])
    assert len(t.columns) == 3
    assert values(t)[1] == [4, MISSING, MISSING]


def test_empty_input():
    assert tf.ingest([]).columns == [] and tf.ingest([]).rows == []
    t = tf.ingest([()])
    assert t.columns == [] and len(t.rows) == 1


def test_generator_consumed_once():
    calls = []

    def gen():
        for i in range(3):
            calls.append(i)
            yield (i,)

    assert values(tf.ingest(gen())) == [[0], [1], [2]]
    assert calls == [0, 1, 2]


def test_strings_and_mappings_are_not_row_sequences():
    with pytest.raises(TypeError, match="cannot ingest str"):
        tf.ingest("abc")
    with pytest.raises(TypeError, match="cannot ingest dict"):
        tf.ingest({"a": [1]})
    with pytest.raises(TypeError, match="no inspector for row item of type str"):
        tf.ingest(["ab", "cd"])


def test_explicit_columns_bind_positionally_and_are_not_mutated():
    mult = Column("M", accessor=CallableAccessor(lambda r: r[0] * r[1]))
    given = ["X", Column("Y"), mult]
    t = tf.ingest([(2, 3)], columns=given)
    assert [c.header for c in t.columns] == ["X", "Y", "M"]
    assert values(t) == [[2, 3, 6]]
    assert given[1].accessor is None
    assert t.columns[1].style is not given[1].style  # adjusting the table must not touch the caller's column
    assert t.header_visible() is True


def test_per_call_and_registered_handlers_take_precedence():
    class Pairs:
        def matches(self, data):
            return isinstance(data, range)

        def items(self, data):
            return [(i, i * i) for i in data]

    assert values(tf.ingest(range(2), handlers=[Pairs()])) == [[0, 0], [1, 1]]
    register_handler(Pairs())
    try:
        assert values(tf.ingest(range(2))) == [[0, 0], [1, 1]]
    finally:
        registry.HANDLERS.pop(0)


def test_string_rows_with_explicit_columns_are_not_split_into_characters():
    t = tf.ingest(["ab", b"cd"], columns=["X", "Y"])
    assert values(t) == [[MISSING, MISSING], [MISSING, MISSING]]


def test_legacy_column_specs_get_a_clear_error():
    with pytest.raises(TypeError, match=r"tableformatter\.model\.Column"):
        tf.ingest([(1,)], columns=[("A", {"col.width": 5})])
