import tableformatter as tfmt
from tableformatter import BuiltinRenderer
from tableformatter.model import Style
from tableformatter.render.builtin.text import display_width

R = BuiltinRenderer(grid=tfmt.FancyGrid())


def test_ragged_rows_render_blank():
    out = tfmt.ingest([(1, 2, 3), (4,)]).render(R)
    assert "None" not in out and "MISSING" not in out
    assert len({len(line) for line in out.splitlines()}) == 1


def test_empty_tables():
    assert tfmt.ingest([]).render(R) == ""
    header_only = tfmt.ingest([], columns=["A", "B"]).render(R)
    assert "A" in header_only and header_only.count("\n") == 4


def test_wide_and_ansi_text_aligns():
    red, reset = "\x1b[31m", "\x1b[0m"
    out = tfmt.ingest([("日本語", red + "x" + reset), ("ab", "y")], columns=["W", "C"]).render(R)
    assert len({display_width(line) for line in out.splitlines()}) == 1


def test_row_text_color_wraps_line_with_reset(monkeypatch):
    monkeypatch.setattr(tfmt.TableColors, "RESET", "<R>")
    t = tfmt.ingest([("a",)], columns=["A"])
    t.rows[0].style = Style(text_color="<C>")
    assert " <C>a <R>" in t.render(R)  # leading pad, colour, text, trailing pad, reset (0.1.x order)


def test_default_renderer_uses_default_grid():
    old = tfmt.DEFAULT_GRID
    try:
        tfmt.set_default_grid(tfmt.SparseGrid())
        assert "║" not in tfmt.ingest([("a",)]).render()
    finally:
        tfmt.set_default_grid(old)


def _within(seconds, func):
    """Run func, failing instead of hanging if it takes longer than `seconds`."""
    import signal

    if not hasattr(signal, "SIGALRM"):  # Windows: no alarm, so no protection against a hang
        return func()

    def timeout(*_):
        raise TimeoutError(f"took longer than {seconds}s")

    old = signal.signal(signal.SIGALRM, timeout)
    signal.alarm(seconds)
    try:
        return func()
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old)


def test_wide_characters_in_a_column_narrower_than_one_character_do_not_hang():
    from tableformatter.model import Column, WrapMode
    narrow = [Column("C", style=Style(max_width=1))]
    out = _within(5, lambda: tfmt.ingest([("日本語",)], columns=narrow).render(R))
    assert "日" in out and "語" in out
    indented = [Column("C", style=Style(max_width=4, wrap_mode=WrapMode.WRAP_WITH_INDENT, wrap_prefix=">>> "))]
    _within(5, lambda: tfmt.ingest([("日本語 日本語",)], columns=indented).render(R))


def test_dropping_and_reordering_columns_keeps_values_under_their_headers():
    t = tfmt.ingest([(1, 2, 3)], columns=["A", "B", "C"])
    del t.columns[0]
    t.columns.reverse()
    out = t.render(tfmt.BuiltinRenderer(grid=tfmt.SparseGrid()))
    assert out.split("\n")[0].split() == ["3", "2"]


def test_added_column_gets_values_from_its_accessor():
    from tableformatter.model import CallableAccessor, Column
    t = tfmt.ingest([(2, 3)], columns=["A", "B"])
    t.columns.append(Column("Sum", accessor=CallableAccessor(lambda r: r[0] + r[1])))
    t.show_header = True
    out = t.render(R)
    assert "Sum" in out and " 5 " in out


def test_row_and_cell_overrides_apply_only_where_set():
    from tableformatter.model import ColumnAlignment
    wide = Style(min_width=4)
    t = tfmt.ingest([("a", "b"), ("c", "d")], columns=[tfmt.model.Column("A", style=wide), tfmt.model.Column("B", style=wide)])
    t.rows[0].cell(t.columns[1]).style = Style(cell_halign=ColumnAlignment.AlignRight)
    t.rows[1].style = Style(cell_halign=ColumnAlignment.AlignCenter)
    lines = t.render(tfmt.BuiltinRenderer(grid=tfmt.SparseGrid())).splitlines()
    assert lines[0] == " a        b "  # only row 0, column B is right-aligned
    assert lines[1] == "  c     d   "  # all of row 1 is centred


def test_header_with_a_line_break_is_drawn_on_two_lines():
    out = tfmt.BuiltinRenderer(grid=tfmt.FancyGrid()).render(tfmt.ingest([(1, 2)], columns=["two\nlines", "B"]))
    assert out.splitlines()[1:3] == ["║ two   │   ║", "║ lines │ B ║"]
