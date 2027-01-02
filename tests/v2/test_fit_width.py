import tableformatter as tfmt
from tableformatter.render.builtin.layout import fit_widths
from tableformatter.render.builtin.text import display_width

LONG = "the quick brown fox jumps over the lazy dog and keeps on running"
ROWS = [("id-1", LONG, "short"), ("id-2", "tiny", LONG)]


def widest(text):
    return max(display_width(line) for line in text.splitlines())


def test_fit_widths_narrows_the_widest_first():
    assert fit_widths([4, 60, 30], [0, 0, 0], 50) == [4, 23, 23]
    assert fit_widths([4, 60, 30], [0, 0, 0], 94) == [4, 60, 30]
    assert fit_widths([10, 10, 10], [0, 0, 0], 20) == [7, 7, 6]
    assert fit_widths([10, 40], [0, 30], 20) == [1, 30]  # a minimum is kept even when the result is too wide


def test_table_is_fitted_to_max_table_width():
    table = tfmt.ingest(ROWS, columns=["ID", "Text", "More"])
    natural = table.render(tfmt.BuiltinRenderer(grid=tfmt.FancyGrid()))
    table.max_table_width = 60
    fitted = table.render(tfmt.BuiltinRenderer(grid=tfmt.FancyGrid()))
    assert widest(natural) > 60 and widest(fitted) == 60
    assert all(display_width(line) == 60 for line in fitted.splitlines())
    assert "║ id-1 │" in fitted and "running" in fitted


def test_renderer_width_overrides_the_table_and_counts_the_grid():
    table = tfmt.ingest(ROWS, columns=["ID", "Text", "More"])
    table.max_table_width = 200
    for grid in (tfmt.FancyGrid(), tfmt.SparseGrid(), tfmt.AlternatingRowGrid("", "")):
        out = table.render(tfmt.BuiltinRenderer(grid=grid, width=44))
        assert widest(out) <= 44, type(grid).__name__


def test_terminal_width(monkeypatch):
    monkeypatch.setenv("COLUMNS", "50")
    renderer = tfmt.BuiltinRenderer(grid=tfmt.FancyGrid(), width="terminal")
    out = tfmt.ingest(ROWS, columns=["ID", "Text", "More"]).render(renderer)
    assert widest(out) == 50


def test_fitting_respects_wrap_mode_and_explicit_widths():
    columns = ["ID", tfmt.Column("Text", wrap_mode=tfmt.WrapMode.TRUNCATE_END), tfmt.Column("More", width=10)]
    out = tfmt.ingest(ROWS, columns=columns).render(tfmt.BuiltinRenderer(grid=tfmt.FancyGrid(), width=50))
    assert widest(out) == 50 and "…" in out
    assert len(out.splitlines()) < 16  # the truncated column does not wrap


def test_fit_edge_cases():
    table = tfmt.ingest([("a", "b")], columns=["A", "B"])
    plain = table.render(tfmt.BuiltinRenderer(grid=tfmt.FancyGrid()))
    assert table.render(tfmt.BuiltinRenderer(grid=tfmt.FancyGrid(), width=80)) == plain  # already narrow: untouched
    crowded = tfmt.ingest([tuple(f"word{i}" for i in range(30))])
    out = crowded.render(tfmt.BuiltinRenderer(grid=tfmt.FancyGrid(), width=10))  # cannot fit: one character each
    assert "w" in out and widest(out) == 30 * 3 + 31
    assert tfmt.ingest([]).render(tfmt.BuiltinRenderer(width=5)) == ""


def test_wide_characters_are_fitted_by_display_width():
    renderer = tfmt.BuiltinRenderer(grid=tfmt.FancyGrid(), width=20)
    out = tfmt.ingest([("日本語のテキストはとても長いです", "x")]).render(renderer)
    assert widest(out) <= 20
