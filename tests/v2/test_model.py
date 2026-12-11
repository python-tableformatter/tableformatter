from tableformatter.model import (
    DEFAULT_STYLE,
    MISSING,
    CallableAccessor,
    Cell,
    Column,
    ColumnAlignment,
    IndexAccessor,
    Row,
    Style,
    Table,
    WrapMode,
)


def test_index_accessor_returns_missing_when_absent():
    assert IndexAccessor(1).get(("a", "b")) == "b"
    assert IndexAccessor(5).get(("a",)) is MISSING
    assert IndexAccessor(0).get(42) is MISSING
    assert not MISSING and repr(MISSING) == "MISSING"


def test_accessors_compare_by_value():
    assert IndexAccessor(2) == IndexAccessor(2)
    assert len({IndexAccessor(2), IndexAccessor(2)}) == 1


def test_callable_accessor_calls_with_item():
    assert CallableAccessor(lambda r: r[0] * 2).get((21,)) == 42


def test_style_merge_later_non_none_wins():
    merged = Style.merge(Style(padding=1, max_width=5), Style(max_width=9), Style(padding=None))
    assert (merged.padding, merged.max_width) == (1, 9)


def _table():
    cols = [Column("A", style=Style(cell_halign=ColumnAlignment.AlignRight)), Column("B")]
    rows = [Row(item=None, cells=[Cell(1), Cell(2, style=Style(cell_halign=ColumnAlignment.AlignCenter))],
                style=Style(text_color="X"))]
    return Table(columns=cols, rows=rows, style=Style(padding=3))


def test_resolve_style_precedence_cell_row_column_table_default():
    t = _table()
    assert t.resolve_style(0).cell_halign is ColumnAlignment.AlignRight
    assert t.resolve_style(0).padding == 3
    assert t.resolve_style(0).wrap_mode is WrapMode.WRAP
    assert t.resolve_style(1, 0).cell_halign is ColumnAlignment.AlignCenter
    assert t.resolve_style(1, 0).text_color == "X"
    assert t.resolve_style(1).text_color == ""


def test_default_style_matches_0_1_defaults():
    assert DEFAULT_STYLE.wrap_prefix == " » "
    assert DEFAULT_STYLE.header_valign is ColumnAlignment.AlignBottom
    assert DEFAULT_STYLE.cell_valign is ColumnAlignment.AlignTop


def test_header_visible_auto():
    assert Table(columns=[Column(None)], rows=[]).header_visible() is False
    assert Table(columns=[Column(None), Column("x")], rows=[]).header_visible() is True
    assert Table(columns=[Column("x")], rows=[], show_header=False).header_visible() is False


def test_columns_do_not_share_style_instances():
    assert Column("a").style is not Column("b").style
