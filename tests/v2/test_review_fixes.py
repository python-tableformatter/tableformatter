"""Behaviour pinned after the independent reviews of the 2.0 work."""
import collections
import dataclasses
import enum
import gc
import io
from typing import Annotated, Any

import pytest

import tableformatter as tfmt
from tableformatter import compat, describe
from tableformatter.model import MISSING

GRID = tfmt.FancyGrid()


def values(table):
    return [[row.cell(column).value for column in table.columns] for row in table.rows]


def headers(table):
    return [column.header for column in table.columns]


def draw(table):
    return table.render(tfmt.BuiltinRenderer(grid=GRID, palette=tfmt.Palette()))


class Color(enum.Enum):
    RED = 1


def test_row_subclasses_are_rows():
    class MyRow(tfmt.Row):
        pass

    table = tfmt.ingest([MyRow(1, 2, text_color="<C>"), (3, 4)], ["x", "y"])
    assert values(table) == [[1, 2], [3, 4]] and table.rows[0].style.text_color == "<C>"


def test_transposed_header_cells_do_not_take_the_column_width_wrap_or_colour():
    columns = ["Id", tfmt.Column("Description", width=4, wrap_mode=tfmt.WrapMode.TRUNCATE_END, min_width=3,
                                 style=tfmt.Style(text_color="<G>"))]
    out = draw(tfmt.ingest([(1, "xxxxxxxxxxxxxxxx")], columns).transpose())
    assert "Description ║ <G>xxx…" in out and "<G>Description" not in out
    out = draw(tfmt.ingest([(1, "x")], ["Id", tfmt.Column("D", min_width=10)]).transpose())
    assert "║ Id ║ 1          ║" in out


def test_enum_values_keep_their_0_1_x_text_when_columns_are_given():
    # compat.generate_table directly: the second call gives no columns, so there is nothing to compare with 0.1.x.
    assert "Color.RED" in compat.generate_table([(Color.RED, 1)], ["c", "n"], grid_style=GRID)
    assert "Color.RED" not in compat.generate_table([(Color.RED, 1)], grid_style=GRID)  # guessed: the name
    assert "║ RED" in draw(tfmt.ingest([(Color.RED, 1)], ["c", "n"]))                      # the 2.0 API: the name


def test_generate_table_names_stay_positional_on_iterable_object_rows():
    # compat.generate_table directly, without the 0.1.x comparison: 0.1.x could not index a Series by position.
    pd = pytest.importorskip("pandas")
    frame = pd.DataFrame({"name": ["a.txt", "b.txt"], "size": [10, 20]})
    out = compat.generate_table([row for _, row in frame.iterrows()], ["name", "size"], grid_style=GRID)
    assert "║ a.txt │ 10   ║" in out

    class Pair:
        first = "attribute"

        def __iter__(self):
            return iter(("x", "y"))

    assert "║ x     │ y      ║" in compat.generate_table([Pair()], ["first", "second"], grid_style=GRID)
    NT = collections.namedtuple("NT", "name total")
    assert "║ x    │ 1     ║" in compat.generate_table([NT("x", 1)], ["name", "count"], grid_style=GRID)


def test_named_columns_over_namedtuples():
    NT = collections.namedtuple("NT", "name total")
    assert values(tfmt.ingest([NT("x", 1)], ["name", "count"])) == [["x", 1]]     # not all are fields: positions
    assert values(tfmt.ingest([NT("x", 1)], ["total", "name"])) == [[1, "x"]]     # all are fields: by name
    assert values(tfmt.ingest([(1, 2)], ["count", "index"])) == [[1, 2]]          # tuple methods are not fields
    assert values(tfmt.ingest([{"count": 9}, (1, 2)], ["count", "index"])) == [[9, MISSING], [1, 2]]


def test_given_names_label_key_and_value_of_a_record_dict():
    table = tfmt.ingest({"a": 1, "b": 2}, ["Key", "Value"])
    assert headers(table) == ["Key", "Value"] and values(table) == [["a", 1], ["b", 2]]
    assert headers(tfmt.ingest({"a": 1}, ["Setting"])) == ["Setting", None]


def test_given_names_select_container_columns_by_label():
    pd = pytest.importorskip("pandas")
    np = pytest.importorskip("numpy")
    frame = pd.DataFrame({"name": ["a", "b"], "size": [1, 2]})
    assert values(tfmt.ingest(frame, ["size"])) == [[1], [2]]
    assert values(tfmt.ingest(frame, ["size", "name"])) == [[1, "a"], [2, "b"]]
    assert values(tfmt.ingest(frame, ["First", "Second"])) == [["a", 1], ["b", 2]]   # no label matches: positions
    assert values(tfmt.ingest({"x": [1, 2], "y": [3, 4]}, ["y"])) == [[3], [4]]
    records = np.rec.array([(1, 2.5)], dtype=[("id", "i4"), ("value", "f4")])
    assert [str(v) for v in values(tfmt.ingest(records, ["value"]))[0]] == ["2.5"]


def test_pandas_series_rows_and_a_series_alone():
    pd = pytest.importorskip("pandas")
    frame = pd.DataFrame({"name": ["a.txt", "b.txt"], "size": [10, 20]})
    table = tfmt.ingest([row for _, row in frame.iterrows()])
    assert headers(table) == ["name", "size"] and values(table)[0] == ["a.txt", 10]
    assert values(tfmt.ingest([row for _, row in frame.iterrows()], ["size"])) == [[10], [20]]
    alone = tfmt.ingest(pd.Series({"a": 1, "b": 2}))
    assert values(alone) == [["a", 1], ["b", 2]] and alone.row_header


def test_nested_annotation_on_a_self_reference_is_bounded():
    @dataclasses.dataclass
    class Node:
        name: str
        parent: Annotated[Any, tfmt.Col(nesting="nested")] = None

    node = Node("n")
    node.parent = node
    out = draw(tfmt.ingest([node]))
    assert "Node(name='n', parent=...)" in out
    loop = {"name": "root"}
    loop["self"] = loop
    table = tfmt.ingest([loop])
    table.nesting_depth = 500
    assert "root" in draw(table)


def test_caches_do_not_grow_without_bound():
    from tableformatter.ingest import registry

    for i in range(3000):
        tfmt.ingest([{f"key{i}": 1}])
    sizes = [len(inspector._cache) for inspector in registry.INSPECTORS if hasattr(inspector, "_cache")]
    assert max(sizes) <= 1024

    made = []
    for i in range(600):
        made.append(dataclasses.make_dataclass(f"Made{i}", [("a", int)]))
        tfmt.ingest([made[-1](1)])
    assert describe.class_info.cache_info().currsize <= 512
    del made
    gc.collect()


def test_none_does_not_make_a_dict_of_rows_a_record():
    table = tfmt.ingest({"alice": {"age": 30}, "bob": None, "carol": {"age": 4}})
    assert headers(table) == [None, "age"] and values(table) == [["alice", 30], ["bob", MISSING], ["carol", 4]]
    assert values(tfmt.ingest({"a": None, "b": None})) == [["a", None], ["b", None]]


def test_things_that_cannot_be_iterated_after_all_are_one_row():
    np = pytest.importorskip("numpy")
    assert "5" in draw(tfmt.ingest(np.array(5)))

    class WriteOnly(io.StringIO):
        def __iter__(self):
            raise io.UnsupportedOperation("not readable")

    assert len(tfmt.ingest(WriteOnly()).rows) == 1


def test_numpy_scalars_fill_a_named_column():
    np = pytest.importorskip("numpy")
    assert [int(v) for (v,) in values(tfmt.ingest(np.arange(3), ["v"]))] == [0, 1, 2]
    assert [float(v) for (v,) in values(tfmt.ingest([np.float32(1.5), np.array(2.0)], ["v"]))] == [1.5, 2.0]


def test_a_nested_table_is_never_wrapped_by_width_fitting():
    table = tfmt.ingest([{"id": 1, "sub": [{"k": "some long value", "n": 123456}, {"k": "other", "n": 2}]}])
    table.nesting_depth = 2
    out = table.render(tfmt.BuiltinRenderer(grid=GRID, palette=tfmt.Palette(), width=24))
    assert "│ k               │ n      ║" in out and "│ some long value │ 123456 ║" in out
    lines = out.splitlines()
    assert len({len(line) for line in lines}) == 1  # wider than asked, but whole

    rows = [{"id": 1, "sub": {"a": 1}}, {"id": 2, "sub": {"a": "a much longer value than before"}}]
    streamed = "".join(tfmt.stream(iter(rows), sample=1, nesting_depth=1, grid_style=GRID, palette=tfmt.Palette()))
    assert "a ║ a much longer value than before" in streamed


def test_an_instance_without_attributes_yet_is_a_blank_row_beside_its_class():
    import types

    table = tfmt.ingest([types.SimpleNamespace(), types.SimpleNamespace(a=1)])
    assert headers(table) == ["a"] and values(table) == [[MISSING], [1]]

    class Job:
        def load(self):
            self.v = 1
            return self

    table = tfmt.ingest([Job(), Job().load()])
    assert headers(table) == ["v"] and values(table) == [[MISSING], [1]]
    lonely = Job()
    assert values(tfmt.ingest([lonely])) == [[lonely]]  # nothing of its class has fields: shown as text
