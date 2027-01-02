import tableformatter as tfmt
from tableformatter.model import Cell, Column, ColumnAlignment, IndexAccessor, Row, Style, Table

GRID = tfmt.FancyGrid()


def render(table):
    return tfmt.BuiltinRenderer(grid=GRID).render(table)


def texts(table):
    from tableformatter.formatting import cell_text
    return [[cell_text(c, r.cell(c)) for c in table.columns] for r in table.rows]


def test_transpose_basic_shape():
    t = tfmt.ingest([(1, 2), (3, 4), (5, 6)], columns=["A", "B"]).transpose()
    assert texts(t) == [["A", "1", "3", "5"], ["B", "2", "4", "6"]]
    assert t.row_header is True and t.header_visible() is False
    assert render(t) == ("╔═══╦═══╤═══╤═══╗\n"
                         "║ A ║ 1 │ 3 │ 5 ║\n"
                         "╟───╫───┼───┼───╢\n"
                         "║ B ║ 2 │ 4 │ 6 ║\n"
                         "╚═══╩═══╧═══╧═══╝\n")


def test_transpose_without_header_has_no_header_column():
    t = tfmt.ingest([(1, 2), (3, 4)]).transpose()
    assert texts(t) == [["1", "3"], ["2", "4"]] and t.row_header is False


def test_transpose_row_header_becomes_header_row():
    t = tfmt.ingest([("x", 1), ("y", 2)], columns=["Name", "N"])
    t.row_header = True
    tt = t.transpose()
    assert [c.header for c in tt.columns] == ["Name", "x", "y"] and tt.header_visible() is True
    assert texts(tt) == [["N", "1", "2"]]


def test_transpose_leaves_original_alone():
    t = tfmt.ingest([(1, 2)], columns=["A", "B"])
    before = render(t)
    tt = t.transpose()
    tt.rows[0].style.text_color = "<X>"
    tt.style.padding = 3
    assert render(t) == before and len(t.columns) == 2


def test_transpose_row_colour_follows_the_data():
    t = tfmt.ingest([("a", "b"), ("c", "d")], columns=["H1", "H2"])
    t.rows[1].style = Style(text_color="<C>")
    out = tfmt.BuiltinRenderer(grid=GRID, palette=tfmt.Palette(reset="<R>")).render(t.transpose())
    lines = out.splitlines()
    assert "<C>c <R>" in lines[1] and "<C>d <R>" in lines[3]
    assert "<C>a" not in out and "<C>H" not in out and "<C>b" not in out


def test_transpose_width_wraps_values():
    t = tfmt.ingest([("one two three", "x")], columns=[Column("Wide", width=5), "Other"])
    out = render(t.transpose())
    assert "one two three" not in out
    assert "║ one   ║" in out and "║ two   ║" in out and "║ three ║" in out


def test_transpose_keeps_formatters():
    t = tfmt.ingest([(1234567, 1234567)], columns=[Column("1234567", formatter=tfmt.FormatCommas()), "Plain"])
    assert texts(t.transpose()) == [["1234567", "1,234,567"], ["Plain", "1234567"]]


def test_transpose_alignment_travels_with_the_values():
    t = tfmt.ingest([("a", "b"), ("ccc", "ddd")], columns=["H", Column("G", cell_halign=ColumnAlignment.AlignRight)])
    lines = render(t.transpose()).splitlines()
    assert lines[1] == "║ H ║ a │ ccc ║" and lines[3] == "║ G ║ b │ ddd ║"
    t = tfmt.ingest([("a", "b"), ("ccc", "d")], columns=["H", Column("G", cell_halign=ColumnAlignment.AlignRight)])
    assert render(t.transpose()).splitlines()[3] == "║ G ║ b │   d ║"


def test_row_max_width_limits_only_its_cells():
    a, b = Column("A", accessor=IndexAccessor(0)), Column("B", accessor=IndexAccessor(1))
    t = Table(columns=[a, b], rows=[Row.of(("aaa bbb", "x")), Row.of(("ccc ddd", "y"))])
    t.rows[0].style = Style(max_width=3)
    assert render(t) == ("╔═════════╤═══╗\n"
                         "║ A       │ B ║\n"
                         "╠═════════╪═══╣\n"
                         "║ aaa     │ x ║\n"
                         "║ bbb     │   ║\n"
                         "╟─────────┼───╢\n"
                         "║ ccc ddd │ y ║\n"
                         "╚═════════╧═══╝\n")


def test_cell_formatter_wins_over_column_formatter():
    from tableformatter.formatting import cell_text
    column = Column("A", formatter=lambda v: "col")
    assert cell_text(column, Cell(1, formatter=lambda v: "cell")) == "cell"
    assert cell_text(column, Cell(1)) == "col"
