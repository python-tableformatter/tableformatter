import tableformatter as tfmt
from tableformatter.formatting import cell_text
from tableformatter.model import MISSING, Cell, Column, Style, WrapMode
from tableformatter.render.builtin.layout import compute_layout


def test_cell_text_rules():
    col = Column("c")
    assert cell_text(col, Cell(MISSING)) == ""
    assert cell_text(col, Cell(None)) == ""
    assert cell_text(col, Cell(12)) == "12"
    seen = []
    fmt = Column("c", formatter=lambda v: seen.append(v) or "f")
    assert cell_text(fmt, Cell(None)) == "f" and seen == [None]
    assert cell_text(fmt, Cell(MISSING)) == "" and seen == [None]


def test_widths_include_header_and_widest_line():
    t = tfmt.ingest([("ab", "x\nlonger")], columns=["Header", "B"])
    lay = compute_layout(t, show_header=True)
    assert lay.widths == [6, 6] and lay.paddings == [1, 1]
    assert lay.cells[0][1] == ["x", "longer"] and lay.row_heights == [2]


def test_max_width_wraps_cell_and_header():
    t = tfmt.ingest([("aaa bbb ccc",)], columns=[Column("Num 1", style=Style(max_width=3))])
    lay = compute_layout(t, show_header=True)
    assert lay.widths == [3]
    assert lay.header == [["Num", "1"]] and lay.header_height == 2
    assert lay.cells[0][0] == ["aaa", "bbb", "ccc"]


def test_truncate_end_and_min_width():
    cols = [Column("A", style=Style(max_width=5, wrap_mode=WrapMode.TRUNCATE_END)),
            Column("B", style=Style(min_width=4))]
    lay = compute_layout(tfmt.ingest([("abcdefgh", "x")], columns=cols), show_header=True)
    assert lay.cells[0][0] == ["abcd…"]
    assert lay.widths == [5, 4]


def test_hidden_header_not_measured():
    lay = compute_layout(tfmt.ingest([("a",)], columns=["Long header"]), show_header=False)
    assert lay.widths == [1] and lay.header is None and lay.header_height == 0


def test_row_without_a_cell_for_a_column_is_blank():
    from tableformatter.model import Row, Table
    a, b = Column("A"), Column("B")
    t = Table(columns=[a, b], rows=[Row.of(None, {a: Cell("x")})])
    lay = compute_layout(t, show_header=True)
    assert lay.cells == [["x", ""]]  # plain one-line text is kept as the text itself; "" is a blank cell
