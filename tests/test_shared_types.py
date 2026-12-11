import tableformatter as tf
from tableformatter import colors, formatting, model
from tableformatter.render.builtin import grids, text


def test_public_types_are_the_v2_objects():
    assert tf.WrapMode is model.WrapMode
    assert tf.ColumnAlignment is model.ColumnAlignment
    assert tf.TableColors is colors.TableColors
    assert tf.FormatBytes is formatting.FormatBytes
    assert tf.FormatCommas is formatting.FormatCommas
    for name in ("Grid", "SparseGrid", "FancyGrid", "AlternatingRowGrid"):
        assert getattr(tf, name) is getattr(grids, name)


def test_legacy_private_aliases_point_at_renamed_functions():
    assert tf._text_wrap is text.text_wrap
    assert tf._printable_width is text.display_width
    assert tf._translate_tabs is text.translate_tabs
    assert tf._pad_columns is text.pad_to_width


def test_set_default_grid_is_seen_by_legacy_code():
    old = grids.get_default_grid()
    try:
        tf.set_default_grid(tf.SparseGrid())
        assert tf.DEFAULT_GRID is grids.get_default_grid()
        assert "║" not in tf.generate_table([("a", "b")])
    finally:
        tf.set_default_grid(old)
