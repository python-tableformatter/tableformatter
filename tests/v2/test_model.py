import pytest

from tableformatter.model import (
    DEFAULT_STYLE,
    MISSING,
    CallableAccessor,
    Cell,
    Column,
    ColumnAlignment,
    IndexAccessor,
    NameAccessor,
    Row,
    Style,
    Table,
    WrapMode,
)


def test_index_accessor_returns_missing_when_absent():
    assert IndexAccessor(1).get(("a", "b")) == "b"
    assert IndexAccessor(5).get(("a",)) is MISSING
    assert IndexAccessor(0).get(42) == 42 and IndexAccessor(1).get(42) is MISSING  # a plain value is a row of one
    assert IndexAccessor(0).get(type("Fields", (), {"__init__": lambda self: setattr(self, "a", 1)})()) is MISSING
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
    a, b = Column("A", style=Style(cell_halign=ColumnAlignment.AlignRight)), Column("B")
    cols = [a, b]
    rows = [Row.of(None, {a: Cell(1), b: Cell(2, style=Style(cell_halign=ColumnAlignment.AlignCenter))},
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


def test_row_cell_derives_missing_cells_from_the_column_accessor():
    a, b, c = Column("A", accessor=IndexAccessor(0)), Column("B", accessor=IndexAccessor(1)), Column("C")
    row = Row.of(("x", "y"), {a: Cell("kept")})
    assert row.cell(a).value == "kept"
    assert row.cell(b).value == "y"
    assert row.cell(b) is row.cell(b)  # derived once, then kept
    assert row.cell(c).value is MISSING


def test_cell_style_can_be_changed_in_place_or_replaced():
    c = Cell(1)
    assert isinstance(c.style, Style) and c.style.is_empty()
    c.style.cell_halign = ColumnAlignment.AlignRight
    assert c.style.cell_halign is ColumnAlignment.AlignRight
    c.style = Style(padding=2)
    assert c.style.padding == 2 and c.style.cell_halign is None
    assert Cell(1).style is not Cell(2).style


class _Obj:
    def __init__(self):
        self.plain = 1
        self.func_value = len

    def method(self):
        return "called"

    @property
    def prop(self):
        return "p"

    @property
    def missing_inside(self):
        raise AttributeError("nope")

    @property
    def broken(self):
        raise RuntimeError("boom")


def test_name_accessor_attributes_methods_and_properties():
    o = _Obj()
    assert NameAccessor("plain").get(o) == 1
    assert NameAccessor("method").get(o) == "called"
    assert NameAccessor("prop").get(o) == "p"
    assert NameAccessor("nothing").get(o) is MISSING


def test_name_accessor_property_errors():
    assert NameAccessor("missing_inside").get(_Obj()) is MISSING
    with pytest.raises(RuntimeError, match="boom"):
        NameAccessor("broken").get(_Obj())


def test_name_accessor_mapping_keys_win_and_are_not_called():
    row = {"items": "value", "f": len}
    assert NameAccessor("items").get(row) == "value"
    assert NameAccessor("f").get(row) is len
    assert NameAccessor("absent").get(row) is MISSING


def test_index_accessor_does_not_look_up_mapping_keys():
    assert IndexAccessor(0).get({0: "zero"}) is MISSING
