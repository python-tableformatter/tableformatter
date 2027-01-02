"""Smaller behaviours settled after the 1.0 reviews: one test per decision."""
import enum

import pytest

import tableformatter as tfmt
from tableformatter import compat, describe

GRID = tfmt.FancyGrid()


def draw(table):
    return tfmt.BuiltinRenderer(grid=GRID).render(table)


# --- type formatters ---------------------------------------------------------------------------------------------

class Level(enum.IntEnum):
    LOW = 1


class Word(str, enum.Enum):
    HI = "hi"


def test_a_str_formatter_applies_to_plain_strings():
    table = tfmt.ingest([["abc", 1]])
    table.formatters = {str: str.upper}
    assert "ABC" in draw(table)


def test_a_registered_str_formatter_applies_to_plain_strings():
    tfmt.register_formatter(str, str.upper)
    try:
        assert "ABC" in draw(tfmt.ingest([["abc"]]))
    finally:
        tfmt.unregister_formatter(str)


def test_an_int_formatter_leaves_bool_alone():
    table = tfmt.ingest([[7, True]])
    table.formatters = {int: lambda value: f"<{value}>"}
    out = draw(table)
    assert "<7>" in out and "True" in out and "<True>" not in out


def test_an_int_formatter_leaves_int_enums_alone():
    table = tfmt.ingest([[7, Level.LOW, Word.HI]])
    table.formatters = {int: lambda value: f"<{value}>", str: lambda value: f"[{value}]"}
    out = draw(table)
    assert "<7>" in out and "LOW" in out and "<" not in out.replace("<7>", "") and "HI" in out and "[" not in out


def test_a_formatter_for_bool_or_for_an_enum_class_still_applies():
    table = tfmt.ingest([[True, Level.LOW]])
    table.formatters = {bool: lambda value: "yes" if value else "no", Level: lambda value: value.name.lower()}
    out = draw(table)
    assert "yes" in out and "low" in out


# --- classes that describe themselves ------------------------------------------------------------------------------

def test_a_misspelt_key_in_the_class_attribute_names_the_class():
    class Typo:
        __tableformatter__ = {"colums": {}}  # noqa: RUF012

        def __init__(self):
            self.w = 2

    with pytest.raises(TypeError, match=r"Typo.*colums"):
        tfmt.ingest([Typo()])


def test_a_misspelt_column_option_names_the_class_and_the_field():
    class Typo2:
        __tableformatter__ = {"columns": {"w": {"hedder": "x"}}}  # noqa: RUF012

        def __init__(self):
            self.w = 2

    with pytest.raises(TypeError, match=r"Typo2\.w.*hedder"):
        tfmt.ingest([Typo2()])


def test_a_misspelt_option_in_field_metadata_names_the_class_and_the_field():
    import dataclasses

    @dataclasses.dataclass
    class Meta:
        w: int = dataclasses.field(default=1, metadata={"tableformatter": {"hedder": "x"}})

    with pytest.raises(TypeError, match=r"Meta\.w.*hedder"):
        tfmt.ingest([Meta()])


def test_an_attrs_private_field_is_headed_by_its_public_name():
    attrs = pytest.importorskip("attrs")

    @attrs.define
    class Private:
        _x: int
        y: int

    out = draw(tfmt.ingest([Private(1, 2)]))
    assert "║ x │ y ║" in out
    assert "_x" in draw(tfmt.ingest([Private(1, 2)], standard_signals=False))


def test_pydantic_extra_values_are_columns():
    pydantic = pytest.importorskip("pydantic")

    class Loose(pydantic.BaseModel):
        model_config = pydantic.ConfigDict(extra="allow")
        a: int

    out = draw(tfmt.ingest([Loose(a=1, b=2), Loose(a=3, c=4)]))
    assert "║ a │ b │ c ║" in out and "║ 1 │ 2 │   ║" in out and "║ 3 │   │ 4 ║" in out


def test_a_marked_method_can_be_asked_for_by_name():
    class Box:
        def __init__(self):
            self.w, self.h = 2, 3

        @tfmt.column("Area")
        def area(self):
            return self.w * self.h

        def unmarked(self):
            return "never called"

    assert "║ 2 │ 6    ║" in draw(tfmt.ingest([Box()], ["w", "area"]))
    assert "║ 6    ║" in draw(tfmt.ingest([Box()], ["area"]))
    assert "never" not in draw(tfmt.ingest([Box()], ["w", "unmarked"]))


def test_clear_cache_is_exported():
    assert tfmt.clear_cache is describe.clear_cache


# --- flattening ------------------------------------------------------------------------------------------------

def test_flattening_keeps_the_plain_values_of_a_mixed_column():
    table = tfmt.ingest([{"a": 1, "b": {"x": 1}}, {"a": 2, "b": 5}, {"a": 3, "b": None}])
    new = table.flatten(table.columns[1])
    assert [column.header for column in new] == ["b", "b.x"]
    out = draw(table)
    assert "║ 1 │   │ 1   ║" in out and "║ 2 │ 5 │     ║" in out and "║ 3 │   │     ║" in out


def test_a_column_flattened_at_ingest_keeps_its_plain_values_too():
    out = draw(tfmt.ingest([{"b": {"x": 1}}, {"b": "n/a"}], [tfmt.Column("b", nesting="flatten")]))
    assert "║ b   │ b.x ║" in out and "║ n/a │     ║" in out


def test_flatten_takes_a_header_or_a_position():
    table = tfmt.ingest([{"a": 1, "b": {"x": 1}, "c": {"y": 2}}])
    assert [column.header for column in table.flatten("b")] == ["b.x"]
    assert [column.header for column in table.flatten(2)] == ["c.y"]
    with pytest.raises(ValueError, match="nope"):
        table.flatten("nope")


# --- the model ---------------------------------------------------------------------------------------------------

def test_a_columns_nesting_mode_travels_through_transpose():
    table = tfmt.ingest([{"name": "a", "extra": {"x": 1}}], ["name", tfmt.Column("extra", nesting="nested")])
    assert "x" in draw(table) and "{'x': 1}" not in draw(table)
    assert "{'x': 1}" not in draw(table.transpose())


def test_a_column_repr_says_where_its_value_comes_from_and_how_it_is_shown():
    text = repr(tfmt.Column("Size", attrib="size", width=8, formatter=tfmt.FormatBytes(), nesting="nested",
                            cell_halign=tfmt.ColumnAlignment.AlignRight))
    assert text == ("Column('Size', attrib='size', formatter=FormatBytes, nesting='nested', max_width=8, "
                    "cell_halign=AlignRight)")
    assert repr(tfmt.Column("n", accessor=tfmt.KeyAccessor(3))) == "Column('n', accessor=KeyAccessor(key=3))"


def test_accessors_are_exported():
    for name in ("Accessor", "AttrAccessor", "CallableAccessor", "ChainAccessor", "IndexAccessor", "ItemAccessor",
                 "KeyAccessor", "NameAccessor"):
        assert hasattr(tfmt, name) and name in tfmt.__all__


# --- guessing ----------------------------------------------------------------------------------------------------

def test_plain_values_fill_a_named_column_through_generate_table():
    # compat.generate_table directly, without the 0.1.x comparison: 0.1.x raised TypeError on these rows.
    out = compat.generate_table([1, 2], ["A"], grid_style=GRID)
    assert "║ 1 ║" in out and "║ 2 ║" in out
    out = compat.generate_table([1, None, 2.5], ["A", "B"], grid_style=GRID)
    assert "║ 1   │   ║" in out and "║ 2.5 │   ║" in out


def test_a_3d_numpy_array_has_a_row_per_first_axis_and_an_array_per_cell():
    numpy = pytest.importorskip("numpy")
    out = draw(tfmt.ingest(numpy.arange(8).reshape(2, 2, 2)))
    assert "║ [0 1] │ [2 3] ║" in out and "║ [4 5] │ [6 7] ║" in out


# --- streaming ---------------------------------------------------------------------------------------------------

def test_a_stream_can_have_a_row_header_and_hide_its_header():
    rows = [{"k": "a", "v": 1}, {"k": "b", "v": 2}, {"k": "c", "v": 3}]
    for options in ({"row_header": True}, {"show_header": False}, {"row_header": True, "show_header": False}):
        table = tfmt.ingest(rows, sample=1)
        table.row_header = options.get("row_header", False)
        table.show_header = options.get("show_header")
        assert "".join(tfmt.stream(rows, sample=1, grid_style=GRID, **options)) == draw(table)


@pytest.mark.parametrize("sample", [None, 0, 2.5, True, "3"])
def test_a_stream_sample_must_be_a_positive_whole_number(sample):
    with pytest.raises(ValueError, match="sample must be a whole number of at least 1"):
        next(tfmt.stream([[1]], sample=sample))


# --- Rich --------------------------------------------------------------------------------------------------------

def test_rich_keeps_a_tab_on_one_line():
    pytest.importorskip("rich")
    out = tfmt.ingest([["a\tb", 1]]).render(tfmt.RichRenderer())
    assert len(out.splitlines()) == 3 and "a   b" in out


def test_rich_draws_a_wide_table_at_its_own_width_when_none_is_given():
    pytest.importorskip("rich")
    table = tfmt.ingest([["x" * 50] * 8])
    assert max(map(len, table.render(tfmt.RichRenderer()).splitlines())) > 400
    assert max(map(len, table.render(tfmt.RichRenderer(width=100)).splitlines())) <= 100
    table.max_table_width = 120
    assert max(map(len, table.render(tfmt.RichRenderer()).splitlines())) <= 120


def test_a_column_with_attrib_beside_plain_names_reads_dict_and_object_rows():
    # compat.generate_table directly, without the 0.1.x comparison: 0.1.x showed the dict's keys as values here.
    columns = ["host", tfmt.Column("CPU", attrib="cpu", formatter="{:.0%}".format)]
    out = compat.generate_table([{"host": "web-1", "cpu": 0.42}], columns, grid_style=GRID)
    assert "║ web-1 │ 42% ║" in out

    class Server:
        def __init__(self):
            self.host, self.cpu = "db-1", 0.5

    assert "║ db-1 │ 50% ║" in compat.generate_table([Server()], columns, grid_style=GRID)
    # Sequence rows keep the 0.1.x rule: without use_attribs, a position.
    assert "║ a    │ 70% ║" in compat.generate_table([("a", 0.7)], columns, grid_style=GRID)


def test_a_nested_tables_header_does_not_end_the_shading_of_the_row_it_is_in():
    pytest.importorskip("colorama")
    table = tfmt.ingest([{"n": 1, "inner": {"a": 1}}, {"n": 2, "inner": [{"a": 2}]}])
    table.nesting_depth = 1
    out = tfmt.BuiltinRenderer(grid=tfmt.AlternatingRowGrid(), palette="colorama").render(table)
    shaded_heading = next(line for line in out.splitlines() if "\x1b[100m" in line and "\x1b[1ma" in line)
    after_heading = shaded_heading.split("\x1b[1ma", 1)[1]
    assert "\x1b[22m" in after_heading                           # bold ends
    assert "\x1b[49m" not in after_heading.rsplit("\x1b[49m║", 1)[0]  # the background ends only at the border


def test_a_row_wrapping_one_dict_or_object_is_read_by_name_through_generate_table():
    # compat.generate_table directly, without the 0.1.x comparison: 0.1.x drew the dict's repr in the first cell.
    class Server:
        def __init__(self):
            self.host, self.cpu = "db-1", 0.5

    rows = [tfmt.Row({"host": "web-1", "cpu": 0.4}, text_color="<R>"), {"host": "web-2", "cpu": 0.9},
            tfmt.Row(Server(), text_color="<G>")]
    out = compat.generate_table(rows, ["host", "cpu"], grid_style=GRID)
    assert "<R>web-1" in out and "<R>0.4" in out and "║ web-2 │ 0.9 ║" in out and "<G>db-1" in out
    assert "<R>7" in compat.generate_table([tfmt.Row(7, text_color="<R>")], ["n"], grid_style=GRID)


@pytest.mark.parametrize("mode", [tfmt.WrapMode.TRUNCATE_END, tfmt.WrapMode.TRUNCATE_FRONT, tfmt.WrapMode.TRUNCATE_HARD,
                                  tfmt.WrapMode.TRUNCATE_MIDDLE])
def test_truncation_counts_wide_characters_by_display_width(mode):
    from wcwidth import wcswidth
    column = tfmt.Column("t", width=10, wrap_mode=mode)
    lines = tfmt.ingest([["日本語のテキストはとても長いです"]], columns=[column]).render().splitlines()
    assert len({wcswidth(line) for line in lines}) == 1, lines
    assert any(char in lines[3] for char in "日本語です"), lines[3]


# Colour codes in text that wraps (issue #48; the cases and the approach come from pull request #51 by DBrotkatze).
RED, BLUE, RESET = "\x1b[31m", "\x1b[34m", "\x1b[0m"
RGB = "\x1b[38;2;255;0;0m"


@pytest.mark.parametrize("text, expected", [
    (RED + "foo bar" + RESET + " baz", [RED + "foo" + RESET, RED + "bar" + RESET, "baz"]),
    (RED + "one" + RESET + " " + BLUE + "two" + RESET, [RED + "one" + RESET, BLUE + "two" + RESET]),
    (RED + "foo bar", [RED + "foo" + RESET, RED + "bar" + RESET]),
    ("a" + RGB + "bcdef" + RESET, ["a" + RGB + "bc" + RESET, RGB + "def" + RESET]),
    ("plain text", ["pla", "in", "tex", "t"]),
])
def test_colour_codes_survive_wrapping(text, expected):
    from tableformatter.render.builtin.text import text_wrap
    assert text_wrap(text, width=3) == expected


def test_a_wrapped_coloured_cell_keeps_its_colour_to_itself():
    rows = [(RED + "a long red sentence that wraps" + RESET, "plain")]
    lines = tfmt.generate_table(rows, [tfmt.Column("c", width=10), "n"], grid_style=tfmt.FancyGrid()).splitlines()[3:6]
    assert lines == [f"║ {RED}a long red{RESET} │ plain ║", f"║ {RED}sentence{RESET}   │       ║",
                     f"║ {RED}that wraps{RESET} │       ║"]


def test_colour_codes_survive_wrapping_with_an_indent():
    column = tfmt.Column("c", width=8, wrap_mode=tfmt.WrapMode.WRAP_WITH_INDENT, wrap_prefix="> ")
    lines = tfmt.generate_table([(RED + "one two three" + RESET,)], [column], grid_style=tfmt.FancyGrid()).splitlines()[3:5]
    assert lines == [f"║ {RED}one two{RESET}  ║", f"║ > {RED}three{RESET}  ║"]


def test_cells_that_are_not_plain_text_are_still_measured_and_padded():
    """Plain one-line text takes short cuts in layout and drawing; these cells must not."""
    rows = [("tab\there", "\x1b[31mred\x1b[0m", "日本語", "two\nlines", ""), ("a", "b", "c", "d", "e")]
    text = tfmt.ingest(rows, ["a", "b", "c", "d", "e"]).render(tfmt.BuiltinRenderer(grid=tfmt.FancyGrid(), palette="none"))
    assert text.splitlines()[3:6] == [
        "║ tab here │ \x1b[31mred\x1b[0m │ 日本語 │ two   │   ║",
        "║          │     │        │ lines │   ║",
        "╟──────────┼─────┼────────┼───────┼───╢"]


def test_a_sampled_table_measures_only_the_sample_even_for_plain_text():
    table = tfmt.ingest([("ab",), ("abcdefgh",)], ["x"], sample=1)
    lines = table.render(tfmt.BuiltinRenderer(grid=tfmt.FancyGrid(), palette="none")).splitlines()
    assert lines[3] == "║ ab ║" and lines[5:8] == ["║ ab ║", "║ cd ║", "║ ef ║"]


def test_a_header_that_is_not_text_is_shown_as_text():
    table = tfmt.ingest([(1, 2)], [tfmt.Column(5), tfmt.Column(2.5)])
    assert table.columns[0].header == "5"
    assert table.render(tfmt.BuiltinRenderer(grid=tfmt.FancyGrid(), palette="none")).splitlines()[1] == "║ 5 │ 2.5 ║"
    table.columns[0].header = 7
    assert table.columns[0].header == "7"
    assert "║ 7 │" in table.render(tfmt.BuiltinRenderer(grid=tfmt.FancyGrid(), palette="none"))
    table.columns[0].header = None
    assert table.columns[0].header is None
