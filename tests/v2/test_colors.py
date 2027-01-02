import sys

import pytest

import tableformatter as tfmt
from tableformatter import Palette
from tableformatter.model import Style


def test_palette_for_library_colorama():
    colorama = pytest.importorskip("colorama")
    p = Palette.for_library("colorama")
    assert p.text_yellow == colorama.Fore.LIGHTYELLOW_EX and p.bg_row == colorama.Back.LIGHTBLACK_EX
    assert p.reset == colorama.Style.NORMAL + colorama.Fore.RESET + colorama.Back.RESET


def test_palette_for_library_colored():
    colored = pytest.importorskip("colored")
    colored.set_tty_aware(False)  # colored emits nothing when output is not a terminal
    try:
        p = Palette.for_library("colored")
    finally:
        colored.set_tty_aware(True)
    assert (p.text_yellow, p.bg_row, p.bold, p.reset) == ("\x1b[38;5;226m", "\x1b[48;5;244m", "\x1b[1m", "\x1b[0m")


def test_palette_none_and_unknown():
    assert Palette.for_library("none") == Palette()
    with pytest.raises(ValueError):
        Palette.for_library("rainbow")


def test_palette_for_missing_library_raises(monkeypatch):
    monkeypatch.setitem(sys.modules, "colored", None)
    with pytest.raises(ImportError, match="colored"):
        Palette.for_library("colored")


def test_renderer_palette_is_per_renderer_and_leaves_globals_and_grid_alone():
    grid = tfmt.AlternatingRowGrid()
    t = tfmt.ingest([("a",), ("b",)], columns=["H"])
    t.rows[0].style = Style(text_color="<C>")
    palette = Palette(bold="<B>", reset="<R>", bg_row="<ALT>", bg_reset="<BR>")
    out = t.render(tfmt.BuiltinRenderer(grid=grid, palette=palette))
    assert "<B>H" in out and "<C>a <R>" in out and "<ALT>" in out
    assert tfmt.TableColors.BOLD == "" and grid.palette is None


def test_renderer_palette_by_library_name():
    colorama = pytest.importorskip("colorama")
    out = tfmt.ingest([("a",)], columns=["H"]).render(tfmt.BuiltinRenderer(palette="colorama"))
    assert colorama.Style.BRIGHT in out


def test_table_colors_global_still_works():
    colorama = pytest.importorskip("colorama")
    try:
        tfmt.TableColors.set_color_library("colorama")
        assert tfmt.TableColors.TEXT_COLOR_YELLOW == colorama.Fore.LIGHTYELLOW_EX
        assert tfmt.TableColors.palette() == Palette.for_library("colorama")
        assert colorama.Style.BRIGHT in tfmt.ingest([("a",)], columns=["H"]).render()
    finally:
        tfmt.TableColors.set_color_library("none")


def test_an_escape_code_colour_is_reset_even_when_the_palette_has_no_reset():
    table = tfmt.ingest([tfmt.Row("a", "x", text_color="\x1b[31m"), tfmt.Row("b", "y", text_color="<plain marker>")],
                        columns=["A", "B"])
    out = table.render(tfmt.BuiltinRenderer(grid=tfmt.FancyGrid(), palette=tfmt.Palette()))
    assert "│ \x1b[31mx \x1b[0m║" in out  # the colour would otherwise run on into the border and the next lines
    assert "│ <plain marker>y ║" in out   # text that is not an escape sequence has nothing to reset
    out = table.render(tfmt.BuiltinRenderer(grid=tfmt.FancyGrid(), palette=tfmt.Palette(reset="<R>")))
    assert "│ \x1b[31mx <R>║" in out


@pytest.mark.parametrize("grid", [tfmt.FancyGrid, tfmt.AlternatingRowGrid, tfmt.SparseGrid, tfmt.InnerGrid])
@pytest.mark.parametrize("transpose", [False, True])
def test_no_escape_codes_when_colours_are_off(grid, transpose):
    """Issue #41: with colours disabled nothing in the output is an escape sequence, whatever the grid."""
    rows = [("a", 1), ("b", 2), ("c", 3), ("d", 4)]
    renderer = tfmt.BuiltinRenderer(grid=grid(), palette="none")
    assert "\x1b" not in tfmt.generate_table(rows, ["name", "n"], transpose=transpose, renderer=renderer)
