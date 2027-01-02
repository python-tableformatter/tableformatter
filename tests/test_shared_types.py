import tableformatter as tfmt
from tableformatter import colors, formatting, model
from tableformatter.render.builtin import grids, text


def test_public_types_are_the_v2_objects():
    assert tfmt.WrapMode is model.WrapMode
    assert tfmt.ColumnAlignment is model.ColumnAlignment
    assert tfmt.TableColors is colors.TableColors
    assert tfmt.FormatBytes is formatting.FormatBytes
    assert tfmt.FormatCommas is formatting.FormatCommas
    for name in ("Grid", "SparseGrid", "FancyGrid", "AlternatingRowGrid"):
        assert getattr(tfmt, name) is getattr(grids, name)


def test_legacy_private_aliases_point_at_renamed_functions():
    assert tfmt._text_wrap is text.text_wrap
    assert tfmt._printable_width is text.display_width
    assert tfmt._translate_tabs is text.translate_tabs
    assert tfmt._pad_columns is text.pad_to_width


def test_set_default_grid_is_seen_by_legacy_code():
    old = grids.get_default_grid()
    try:
        tfmt.set_default_grid(tfmt.SparseGrid())
        assert tfmt.DEFAULT_GRID is grids.get_default_grid()
        assert "║" not in tfmt.generate_table([("a", "b")])
    finally:
        tfmt.set_default_grid(old)
