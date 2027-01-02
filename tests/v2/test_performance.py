"""Rendering must stay faster than 0.1.x. Timed as a ratio on the same machine, best of several runs.

Measured when the limit was set (2027-01): 0.5x to 0.75x of the 0.1.x time for these tables. The limit leaves room
for a loaded machine, not for a regression: benchmarks/compare.py shows the real numbers.

Not run on CI (where CI is set in the environment): shared runners are too uneven for timing to mean anything."""
import gc
import os
import time

import oracle
import pytest

import tableformatter as tfmt
from tableformatter.compat import legacy_table

pytestmark = pytest.mark.skipif(bool(os.environ.get("CI")), reason="timing is a development check, not a CI gate")

ROWS = [tuple(f"r{r}c{c}" if c % 3 else r * c for c in range(10)) for r in range(2000)]
COLS = [f"Col{c}" for c in range(10)]
GRID = tfmt.AlternatingRowGrid('', '')


def _timed(func):
    gc.disable()  # a collection landing in one run but not the other would skew the ratio
    try:
        start = time.perf_counter()
        func()
        return time.perf_counter() - start
    finally:
        gc.enable()


COLOURED = [tfmt.Row(*row, text_color="<C>") for row in ROWS]


def _compare(legacy_call, v2_call):
    legacy_times, v2_times = [], []
    for _ in range(7):  # interleaved, so both see the same machine load
        legacy_times.append(_timed(legacy_call))
        v2_times.append(_timed(v2_call))
    legacy, v2 = min(legacy_times), min(v2_times)
    assert v2 <= legacy * 0.95, f"{v2:.3f}s vs 0.1.x {legacy:.3f}s ({v2 / legacy:.2f}x)"


def test_ingest_with_aligned_numbers_is_faster_than_0_1_x():
    renderer = tfmt.BuiltinRenderer(grid=GRID)
    _compare(lambda: oracle.generate_table(ROWS, COLS, grid_style=GRID),
             lambda: tfmt.ingest(ROWS, columns=COLS).render(renderer))


def test_compat_path_is_faster_than_0_1_x():
    renderer = tfmt.BuiltinRenderer(grid=GRID)
    _compare(lambda: oracle.generate_table(ROWS, COLS, grid_style=GRID),
             lambda: renderer.render(legacy_table(ROWS, COLS)))


def test_coloured_rows_are_faster_than_0_1_x():
    renderer = tfmt.BuiltinRenderer(grid=GRID)
    _compare(lambda: oracle.generate_table(COLOURED, COLS, grid_style=GRID),
             lambda: renderer.render(legacy_table(COLOURED, COLS)))


def test_wrapped_and_truncated_text_is_faster_than_0_1_x():
    rows = [(f"r{r}", "wörd " * 12, "x" * 50) for r in range(600)]
    columns = ["a", tfmt.Column("b", width=20), tfmt.Column("c", width=10, wrap_mode=tfmt.WrapMode.TRUNCATE_END)]
    renderer = tfmt.BuiltinRenderer(grid=GRID)
    _compare(lambda: oracle.generate_table(rows, columns, grid_style=GRID),
             lambda: renderer.render(legacy_table(rows, columns)))
