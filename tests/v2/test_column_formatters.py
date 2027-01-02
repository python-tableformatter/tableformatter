"""Formatters that look at their whole column first (for_column), and AlignDecimal built on that."""
import decimal
import io

import pytest

import tableformatter as tfmt
from tableformatter import cli

FANCY = tfmt.BuiltinRenderer(grid=tfmt.FancyGrid(), palette="none")


def body(table_or_text):
    """The cell texts, padding included, of the data rows of a fancy-grid table."""
    text = table_or_text if isinstance(table_or_text, str) else table_or_text.render(FANCY)
    lines = [line for line in text.splitlines() if line.startswith("║")]
    return [[cell[1:-1] for cell in line.strip("║").split("│")] for line in lines[1:]]


class Share(tfmt.ColumnFormatter):
    """Each value as a share of its column's total."""

    calls = 0

    def for_column(self, values):
        type(self).calls += 1
        total = sum(values)
        return lambda value: f"{value / total:.0%}"


def test_a_column_formatter_sees_its_column_once_before_formatting():
    Share.calls = 0
    table = tfmt.ingest([(1, "a"), (1, "b"), (2, "c")], [tfmt.Column("n", formatter=Share()), "s"])
    assert [row[0].strip() for row in body(table)] == ["25%", "25%", "50%"] and Share.calls == 1


def test_a_type_formatter_is_bound_to_each_column_separately():
    table = tfmt.ingest([(1, 10), (3, 10)], ["a", "b"])
    table.formatters[int] = Share()
    assert [[cell.strip() for cell in row] for row in body(table)] == [["25%", "50%"], ["75%", "50%"]]


def test_a_column_formatter_called_with_one_value_works_alone():
    assert Share()(5) == "100%" and tfmt.AlignDecimal()(1.5) == "1.5"


def test_align_decimal_lines_up_the_points_without_changing_digits():
    column = tfmt.Column("n", formatter=tfmt.AlignDecimal())
    rows = [(12.5,), (3.25,), (1000,), (None,), (-0.125,), (decimal.Decimal("7.10"),)]
    assert [row[0] for row in body(tfmt.ingest(rows, [column]))] == [
        "  12.5  ", "   3.25 ", "1000    ", "        ", "  -0.125", "   7.10 "]


def test_align_decimal_handles_text_separators_percent_and_odd_numbers():
    column = tfmt.Column("n", formatter=tfmt.AlignDecimal())
    rows = [("1,234.5",), ("40%",), (1e-07,), (float("nan"),), ("n/a",), (True,)]
    assert [row[0] for row in body(tfmt.ingest(rows, [column]))] == [
        "1,234.5", "   40% ", "  1e-07", "    nan", "n/a    ", "True   "]


def test_whole_numbers_come_out_right_justified():
    assert [row[0] for row in body(tfmt.ingest([{"count": 5}, {"count": 12345}]))] == ["    5", "12345"]


def test_guessed_tables_align_numbers_by_default_and_mixed_ints_and_floats_together():
    table = tfmt.ingest([{"name": "a", "price": 12.5}, {"name": "bb", "price": 3}, {"name": "c", "price": 0.125}])
    assert body(table) == [["a   ", "12.5  "], ["bb  ", " 3    "], ["c   ", " 0.125"]]


def test_opting_out_per_column_and_per_table():
    rows = [{"price": 12.5}, {"price": 3}]
    assert [row[0] for row in body(tfmt.ingest(rows, [tfmt.Column("price", formatter=str)]))] == ["12.5 ", "3    "]
    table = tfmt.ingest(rows)
    table.default_formatters = False
    assert [row[0] for row in body(table)] == ["12.5 ", "3    "]


def test_tables_drawn_for_0_1_x_style_calls_are_not_aligned():
    text = tfmt.generate_table([(12.5,), (3,)], ["price"], grid_style=tfmt.FancyGrid())
    assert [row[0] for row in body(text)] == ["12.5 ", "3    "]


def test_fields_are_not_lined_up_in_a_transposed_table_or_a_single_object():
    table = tfmt.ingest([{"age": 31, "height": 1.85}]).transpose()
    lines = [line for line in table.render(FANCY).splitlines() if line.startswith("║")]
    assert lines == ["║    age ║ 31   ║", "║ height ║ 1.85 ║"]
    lines = [line for line in tfmt.ingest({"age": 31, "height": 1.85}).render(FANCY).splitlines() if line.startswith("║")]
    assert lines == ["║ age    ║ 31   ║", "║ height ║ 1.85 ║"]


def test_sampled_and_streamed_rows_use_what_the_sample_showed():
    rows = [{"n": 1.5}, {"n": 22.25}, {"n": 333.125}]
    table = tfmt.ingest(rows, sample=2)
    assert [row[0].rstrip() for row in body(table)][:2] == [" 1.5", "22.25"]
    text = "".join(tfmt.stream(iter(rows), sample=2, grid_style=tfmt.FancyGrid(), palette="none"))
    assert [row[0].rstrip() for row in body(text)][:2] == [" 1.5", "22.25"]


def test_the_rich_renderer_aligns_too():
    pytest.importorskip("rich")
    text = tfmt.ingest([{"n": 12.5}, {"n": 3.25}]).render(tfmt.RichRenderer())
    assert "12.5 " in text and " 3.25" in text


def test_the_command_aligns_decimals_and_keeps_numbers_flush_right():
    out = io.StringIO()
    cli.main(["-g", "fancy"], stdin=io.BytesIO(b"name,price\na,12.5\nbb,3.25\nc,1000\n"), stdout=out, stderr=io.StringIO())
    assert [line for line in out.getvalue().splitlines() if line.startswith("║")] == [
        "║ name │   price ║", "║ a    │   12.5  ║", "║ bb   │    3.25 ║", "║ c    │ 1000    ║"]


def _narrow(mode):
    table = tfmt.ingest([{"n": 1}, {"n": 22}, {"n": 123456789.25}])
    table.columns[0].style.max_width = 6
    table.columns[0].style.wrap_mode = mode
    return table


@pytest.mark.parametrize("mode, expected", [
    (tfmt.WrapMode.TRUNCATE_END, ["1", "22", "12345…"]),
    (tfmt.WrapMode.TRUNCATE_HARD, ["1", "22", "123456"]),
    (tfmt.WrapMode.TRUNCATE_FRONT, ["1", "22", "…89.25"]),
    (tfmt.WrapMode.WRAP, ["1", "22", "123456", "789.25"]),
])
def test_a_column_too_narrow_for_its_aligned_numbers_keeps_the_digits_not_the_padding(mode, expected):
    assert [row[0].strip() for row in body(_narrow(mode))] == expected


def test_the_rich_renderer_keeps_the_digits_in_a_narrow_column_too():
    pytest.importorskip("rich")
    text = _narrow(tfmt.WrapMode.TRUNCATE_END).render(tfmt.RichRenderer())
    assert "│ 1 " in text.replace("┃", "│") and "22" in text


def test_a_column_aware_formatter_for_text_is_bound_to_its_column():
    class Widest(tfmt.ColumnFormatter):
        def for_column(self, values):
            width = max(len(value) for value in values)
            return lambda value: value.rjust(width, ".")

    table = tfmt.ingest([{"s": "a"}, {"s": "bbbb"}])
    table.formatters = {str: Widest()}
    assert [row[0] for row in body(table)] == ["...a", "bbbb"]


def test_an_index_accessor_with_a_key_is_blank_for_list_rows():
    class Record:
        def __getitem__(self, key):
            return {"name": "x"}[key]

    table = tfmt.ingest([Record(), ["a", "b"]], [tfmt.Column("Name", accessor=tfmt.IndexAccessor("name"))])
    assert [row[0].strip() for row in body(table)] == ["x", ""]


def test_numpy_numbers_loose_in_rows_are_aligned_like_python_numbers():
    numpy = pytest.importorskip("numpy")
    rows = [{"n": numpy.int64(5), "f": numpy.float32(1.5)}, {"n": numpy.int64(1234), "f": numpy.float64(22.25)},
            {"n": 7, "f": 3}]
    assert body(tfmt.ingest(rows)) == [["   5", " 1.5 "], ["1234", "22.25"], ["   7", " 3   "]]


def test_numpy_bools_are_not_numbers():
    numpy = pytest.importorskip("numpy")
    assert [row[0] for row in body(tfmt.ingest([{"b": numpy.bool_(True)}, {"b": numpy.bool_(False)}]))] == ["True ", "False"]


def test_numbers_written_in_wide_digits_line_up_by_what_they_take_on_screen():
    column = tfmt.Column("n", formatter=tfmt.AlignDecimal())
    twelve_and_a_half, thousand = "\uff11\uff12.\uff15", "\uff11\uff10\uff10\uff10"  # full-width digits: two cells each
    rows = [(twelve_and_a_half,), ("3.25",), (thousand,)]
    assert [row[0] for row in body(tfmt.ingest(rows, [column]))] == [
        "    " + twelve_and_a_half, "       3.25", thousand + "   "]
