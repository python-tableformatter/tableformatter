"""The 0.1.x public names, now served by the 1.0 core."""
import oracle
import pytest

import tableformatter as tfmt
from tableformatter.model import CallableAccessor, IndexAccessor, NameAccessor

GRID = tfmt.FancyGrid()
ROWS = [("a1", "b1", 1000), ("a2 is long text", "b2", 2000000)]


class Obj:
    def __init__(self, a, b):
        self.a, self.b = a, b


def test_column_accepts_0_1_x_arguments():
    column = tfmt.Column("Name", 12, "name", tfmt.WrapMode.TRUNCATE_END, " > ", 2, tfmt.ColumnAlignment.AlignCenter,
                         tfmt.ColumnAlignment.AlignTop, tfmt.ColumnAlignment.AlignRight, tfmt.ColumnAlignment.AlignBottom,
                         str, len)
    style = column.style
    assert (column.header, column.attrib, column.formatter, column.obj_formatter) == ("Name", "name", str, len)
    assert (style.max_width, style.wrap_mode, style.wrap_prefix, style.padding) == (12, tfmt.WrapMode.TRUNCATE_END, " > ", 2)
    assert (style.header_halign, style.header_valign, style.cell_halign, style.cell_valign) == (
        tfmt.ColumnAlignment.AlignCenter, tfmt.ColumnAlignment.AlignTop, tfmt.ColumnAlignment.AlignRight,
        tfmt.ColumnAlignment.AlignBottom)


def test_row_single_string_value():
    out = tfmt.generate_table([tfmt.Row("abc", text_color=""), tfmt.Row("de", text_color="")], ["Only"], grid_style=GRID)
    assert "║ abc  ║" in out and "║ de   ║" in out


def test_row_values_and_item():
    assert tfmt.Row(1, 2).item == (1, 2) and tfmt.Row(1, 2).values == (1, 2)
    assert tfmt.Row("x").item == "x" and tfmt.Row("x", text_color="<C>").style.text_color == "<C>"


def test_tableformatter_setters():
    columns = ["A", tfmt.Column("B", width=4), "C"]
    new = tfmt.TableFormatter(columns, grid_style=GRID)
    old = oracle.table_formatter(columns, grid_style=GRID)
    for formatter in (new, old):
        formatter.set_formatter("C", tfmt.FormatCommas())
        formatter.set_cell_alignment(2, tfmt.ColumnAlignment.AlignRight, tfmt.ColumnAlignment.AlignBottom)
        formatter.set_header_alignment("A", tfmt.ColumnAlignment.AlignCenter)
        formatter.set_default_cell_alignment(tfmt.ColumnAlignment.AlignCenter, tfmt.ColumnAlignment.AlignCenter)
        formatter.set_default_header_alignment(tfmt.ColumnAlignment.AlignRight)
    assert new.generate_table(ROWS) == old.generate_table(ROWS)
    assert "2,000,000" in new.generate_table(ROWS)
    with pytest.raises(ValueError, match="Invalid column name: x"):
        new.set_formatter("x", str)
    with pytest.raises(IndexError, match="Invalid column position: 7"):
        new.set_formatter(7, str)


@pytest.mark.parametrize("options", [
    {}, {"transpose": True}, {"row_show_header": True}, {"transpose": True, "row_show_header": True},
    {"show_header": False}, {"cell_padding": 0, "max_column_width": 6},
])
def test_tableformatter_options_match_0_1_x(options):
    columns = ["A", "B", "C"]
    for grid in (tfmt.FancyGrid(), tfmt.AlternatingRowGrid("", "")):
        new = tfmt.TableFormatter(columns, grid_style=grid, **options).generate_table(ROWS)
        assert new == oracle.table_formatter(columns, grid_style=grid, **options).generate_table(ROWS)


def test_transposed_without_header_is_left_aligned():
    # 0.1.x right-aligned the first column here, as if it were the header column. Changed on purpose.
    out = tfmt.TableFormatter(["A", "B", "C"], grid_style=GRID, show_header=False, transpose=True).generate_table(ROWS)
    assert out.splitlines()[1] == "║ a1   │ a2 is long text ║"


def test_force_transpose_and_table_model():
    formatter = tfmt.TableFormatter(["A", "B", "C"], grid_style=GRID)
    assert formatter.generate_table(ROWS, force_transpose=True) == tfmt.TableFormatter(
        ["A", "B", "C"], grid_style=GRID, transpose=True).generate_table(ROWS)
    table = formatter.table(ROWS)
    assert [c.header for c in table.columns] == ["A", "B", "C"] and len(table.rows) == 2


def test_tableformatter_use_attribs_checks_columns_at_once():
    with pytest.raises(ValueError, match="Attribute name or Object formatter is required for B"):
        tfmt.TableFormatter([tfmt.Column("A", attrib="a"), "B"], use_attribs=True)


def test_generate_table_renderer_option():
    class Shout:
        def render(self, table):
            return f"{len(table.rows)} ROWS"

    assert tfmt.generate_table(ROWS, ["A", "B", "C"], renderer=Shout()) == "2 ROWS"


def test_generate_table_objects_with_column_objects_matches_0_1_x():
    rows = [tfmt.Row(Obj(1, "x"), text_color=""), Obj(2, "y")]
    columns = [tfmt.Column("A", attrib="a"), tfmt.Column("B", obj_formatter=lambda o: o.b * 2)]
    out = tfmt.generate_table(rows, columns, grid_style=GRID)
    assert out == oracle.generate_table(rows, columns, grid_style=GRID) and "xx" in out


def test_ingest_accepts_row_objects():
    table = tfmt.ingest([tfmt.Row(1, 2, text_color="<C>"), (3, 4)], columns=["A", "B"])
    assert [[r.cell(c).value for c in table.columns] for r in table.rows] == [[1, 2], [3, 4]]
    assert table.rows[0].style.text_color == "<C>" and table.rows[0].item == (1, 2)


def test_ingest_binds_column_sources():
    columns = [tfmt.Column("A", attrib="a"), tfmt.Column("L", obj_formatter=lambda o: o.b.upper()), "third"]
    table = tfmt.ingest([Obj(1, "x")], columns=columns)
    assert isinstance(table.columns[0].accessor, NameAccessor)
    assert isinstance(table.columns[1].accessor, CallableAccessor)
    assert table.columns[2].accessor == IndexAccessor(2)
    assert [table.rows[0].cell(c).value for c in table.columns[:2]] == [1, "X"]
    assert columns[0].accessor is None


def test_handler_columns_are_copied():
    from tableformatter.ingest import Extracted

    shared = [tfmt.Column("one", accessor=IndexAccessor(0))]

    class Named:
        def matches(self, data):
            return isinstance(data, frozenset)

        def extract(self, data):
            return Extracted([(1,)], shared)

    first = tfmt.ingest(frozenset(), handlers=[Named()])
    first.columns[0].header = "renamed"
    assert tfmt.ingest(frozenset(), handlers=[Named()]).columns[0].header == "one"


def test_two_dimensional_structured_array_is_not_taken_as_records():
    np = pytest.importorskip("numpy")
    data = np.zeros((2, 2), dtype=[("a", "i4"), ("b", "f4")])
    assert tfmt.ingest(data).header_visible() is False


def test_old_module_is_gone():
    with pytest.raises(ImportError):
        import tableformatter._legacy  # noqa: F401
