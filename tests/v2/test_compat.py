import oracle
import pytest

import tableformatter as tfmt
from tableformatter import compat
from tableformatter.model import ColumnAlignment, WrapMode


def test_column_from_spec_maps_options():
    spec = tfmt.Column("A", width=5, wrap_mode=WrapMode.TRUNCATE_END, cell_padding=2,
                       cell_halign=ColumnAlignment.AlignRight, attrib="x", formatter=str)
    col = compat.column_from_spec(spec, 0, use_attribs=True)
    assert col.header == "A" and col.accessor.get(_O("v", 0)) is None and col.formatter is str
    assert compat.column_from_spec(tfmt.Column("A", attrib="a"), 0, use_attribs=True).accessor.get(_O("v", 0)) == "v"
    assert (col.style.max_width, col.style.wrap_mode, col.style.padding, col.style.cell_halign) == \
        (5, WrapMode.TRUNCATE_END, 2, ColumnAlignment.AlignRight)


def test_option_keys_match_0_1_x():
    for name in ("COL_OPT_WIDTH", "COL_OPT_WRAP_MODE", "COL_OPT_WRAP_INDENT_PREFIX", "COL_OPT_FIELD_FORMATTER",
                 "COL_OPT_OBJECT_FORMATTER", "COL_OPT_HEADER_HALIGN", "COL_OPT_HEADER_VALIGN", "COL_OPT_CELL_HALIGN",
                 "COL_OPT_CELL_VALIGN", "COL_OPT_CELL_PADDING", "COL_OPT_ATTRIB_NAME", "ROW_OPT_TEXT_COLOR",
                 "ROW_OPT_TEXT_BACKGROUND"):
        assert getattr(compat, name) == getattr(tfmt.TableFormatter, name)


def test_row_tagger_returning_none_means_no_options():
    def tagger(row):
        return None if row[0] == "a" else {compat.ROW_OPT_TEXT_COLOR: "<C>"}

    t = compat.legacy_table([("a",), ("b",)], ["H"], row_tagger=tagger)
    assert t.rows[0].style.text_color is None and t.rows[1].style.text_color == "<C>"


def _same_as_0_1_x(rows, columns=None, **kwargs):
    grid = tfmt.FancyGrid()
    expected = oracle.generate_table(rows, columns, grid_style=grid, **kwargs)
    actual = tfmt.BuiltinRenderer(grid=grid).render(compat.legacy_table(rows, columns, **kwargs))
    assert actual == expected, f"\n--- 0.1.x\n{expected}\n--- v2\n{actual}"
    return actual


def test_dict_of_unequal_lists_is_a_row_per_key_now():
    out = tfmt.BuiltinRenderer(grid=tfmt.FancyGrid()).render(compat.legacy_table({"a": [1, 2], "b": [3]}))
    assert out.splitlines()[1] == "║ a ║ 1 │ 2 ║" and out.splitlines()[3] == "║ b ║ 3 │   ║"


def test_dict_with_columns_given_still_pads_as_0_1_x():
    out = _same_as_0_1_x({"a": [1, 2], "b": [3]}, ["A", "B"])
    assert "║ 2 │   ║" in out


class _O:
    def __init__(self, a, b):
        self.a, self.b = a, b


def _none_formatter(value):
    return "n/a" if value is None else str(value)


def test_formatter_runs_for_missing_attribute_and_key():
    columns = [tfmt.Column("A", attrib="a"), tfmt.Column("Z", attrib="zzz", formatter=_none_formatter)]
    assert "n/a" in _same_as_0_1_x([_O(1, 2), {"a": 3}], columns)


def test_attribute_beats_dict_key_as_in_0_1_x():
    _same_as_0_1_x([{"items": "value", "a": 1}], [tfmt.Column("I", attrib="items"), tfmt.Column("A", attrib="a")])


def test_object_formatter_gets_the_raw_row():
    np = pytest.importorskip("numpy")
    pd = pytest.importorskip("pandas")
    columns = ["A", "B", tfmt.Column("Sum", obj_formatter=lambda r: str(r.sum()))]
    _same_as_0_1_x(np.array([[1, 2, 0], [3, 4, 0]]), columns)
    _same_as_0_1_x(pd.DataFrame({"x": [1, 3], "y": [2, 4], "z": [0, 0]}), columns)
    _same_as_0_1_x([[1, 2, 0]], ["A", "B", tfmt.Column("T", obj_formatter=lambda r: type(r).__name__)])


def test_object_formatter_not_run_past_a_short_row():
    out = _same_as_0_1_x([(1,), (2, 3)], ["A", tfmt.Column("B", obj_formatter=lambda r: "called")])
    assert out.count("called") == 1


def test_explicit_row_options_beat_the_tagger():
    def tagger(row):
        return {compat.ROW_OPT_TEXT_COLOR: "<T>"}

    t = compat.legacy_table([tfmt.Row(1, text_color="<R>"), (2,)], ["A"], row_tagger=tagger)
    assert [r.style.text_color for r in t.rows] == ["<R>", "<T>"]
    t = compat.legacy_table([tfmt.Row(_O(1, 2), text_color="<R>"), _O(3, 4)], [tfmt.Column("A", attrib="a")],
                            row_tagger=tagger)
    assert [r.style.text_color for r in t.rows] == ["<R>", "<T>"]


def test_tagger_sees_objects_but_not_dict_rows():
    seen = []

    def tagger(row):
        seen.append(row)
        return {}

    o = _O(1, 2)
    compat.legacy_table([o, {"a": 3}], [tfmt.Column("A", attrib="a")], row_tagger=tagger)
    assert seen == [o]


def test_dataframe_values_keep_their_column_types():
    # 0.1.x read DataFrame.values, which turned the ints of a mixed frame into floats ("1.0"). Changed on purpose.
    pd = pytest.importorskip("pandas")
    frame = pd.DataFrame({"i": [1, 2], "f": [0.5, 1.5]})
    out = tfmt.BuiltinRenderer(grid=tfmt.FancyGrid()).render(compat.legacy_table(frame))
    assert "║ 1 │ 0.5 ║" in out
    assert "1.0" in _same_as_0_1_x(frame, ["i", "f"])


def test_plain_names_select_keys_when_they_match():
    rows = [{"b": 2, "a": 1}, {"a": 3, "b": 4}]
    out = tfmt.BuiltinRenderer(grid=tfmt.FancyGrid()).render(compat.legacy_table(rows, ["a", "b"]))
    assert "║ 1 │ 2 ║" in out and "║ 3 │ 4 ║" in out
    _same_as_0_1_x(rows, ["First", "Second"])  # no name matches: positional, as in 0.1.x


def test_row_tagger_without_columns():
    def tagger(row):
        return {compat.ROW_OPT_TEXT_COLOR: "<T>"} if row["n"] > 1 else None

    t = compat.legacy_table([{"n": 1}, {"n": 2}], row_tagger=tagger)
    assert [r.style.text_color for r in t.rows] == [None, "<T>"]
