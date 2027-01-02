import dataclasses

import pytest

import tableformatter as tfmt

GRID = tfmt.FancyGrid()


def joined(*args, **kwargs):
    return "".join(tfmt.stream(*args, grid_style=GRID, **kwargs))


def records(count):
    for i in range(count):
        yield {"id": i, "text": "x" * (i % 7 + 1), "extra" if i > 2 else "note": i * 1000}


def test_stream_equals_sampled_render():
    rows = [{"id": 1, "text": "short"}, {"id": 2, "text": "tiny"},
            {"id": 3, "text": "a value much wider than the sample saw", "late_key": "ignored"}]
    out = joined(iter(rows), sample=2)
    assert out == tfmt.ingest(rows, sample=2).render(tfmt.BuiltinRenderer(grid=GRID))
    assert "late_key" not in out and "ignored" not in out
    assert "║ 3  │ a     ║" in out and "║    │ much  ║" in out


@pytest.mark.parametrize("grid", [tfmt.FancyGrid(), tfmt.SparseGrid(), tfmt.AlternatingRowGrid("<A>", "<B>", "<R>")])
@pytest.mark.parametrize("sample", [1, 3, 50])
def test_stream_matches_render_for_every_grid(grid, sample):
    rows = list(records(12))
    out = "".join(tfmt.stream(iter(rows), sample=sample, grid_style=grid))
    assert out == tfmt.ingest(rows, sample=sample).render(tfmt.BuiltinRenderer(grid=grid))


def test_chunks_are_whole_lines_and_arrive_row_by_row():
    chunks = list(tfmt.stream(records(6), sample=2, grid_style=GRID))
    assert all(chunk.endswith("\n") for chunk in chunks)
    assert len(chunks) == 1 + 4 + 1  # the sampled part, one per later row, the bottom border
    assert chunks[-1].startswith("╚")


def test_stream_is_lazy():
    seen = []

    def source():
        for i in range(100):
            seen.append(i)
            yield (i, i * 2)

    chunks = tfmt.stream(source(), ["A", "B"], sample=3, grid_style=GRID)
    next(chunks)
    assert seen == [0, 1, 2]
    next(chunks)
    assert seen == [0, 1, 2, 3]


def test_stream_edges():
    assert joined(iter([]), ["A"]) == tfmt.ingest([], columns=["A"]).render(tfmt.BuiltinRenderer(grid=GRID))
    assert joined(iter([])) == ""
    short = [(1, 2)]
    assert joined(iter(short), ["A", "B"], sample=20) == tfmt.ingest(short, columns=["A", "B"]).render(
        tfmt.BuiltinRenderer(grid=GRID))
    stopped = tfmt.stream(((i,) for i in range(1000)), sample=2, grid_style=GRID)
    next(stopped)
    stopped.close()  # a consumer that stops early: no error
    with pytest.raises(ValueError):
        next(tfmt.stream([], sample=0))


def test_non_streams_are_drawn_whole():
    data = {"a": [1, 2], "b": [3, 4]}
    assert list(tfmt.stream(data, grid_style=GRID)) == [tfmt.ingest(data).render(tfmt.BuiltinRenderer(grid=GRID))] or \
        joined(data) == tfmt.ingest(data).render(tfmt.BuiltinRenderer(grid=GRID))


def test_stream_options_formatters_colours_and_width():
    @dataclasses.dataclass
    class Event:
        name: str
        size: int

    def events():
        yield Event("the first", 1024)
        yield tfmt.Row(Event("second event with a long name", 5 * 1024 * 1024), text_color="<C>")

    out = "".join(tfmt.stream(events(), sample=1, grid_style=GRID, palette=tfmt.Palette(reset="<R>"),
                              formatters={int: tfmt.FormatBytes()}, style=tfmt.Style(padding=2), width=40))
    assert "1024.00  B" in out and "5.00 MB" in out and "<C>second" in out
    assert all(tfmt.render.builtin.text.display_width(line.replace("<C>", "").replace("<R>", "")) <= 40
               for line in out.splitlines())
