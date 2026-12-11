"""Rendering must not be slower than 0.1.x. Timed as a ratio on the same machine, best of several runs."""
import gc
import time

import tableformatter as tf
from tableformatter import _legacy

ROWS = [tuple(f"r{r}c{c}" if c % 3 else r * c for c in range(10)) for r in range(2000)]
COLS = [f"Col{c}" for c in range(10)]
GRID = tf.AlternatingRowGrid('', '')


def _timed(func):
    gc.disable()  # a collection landing in one run but not the other would skew the ratio
    try:
        start = time.perf_counter()
        func()
        return time.perf_counter() - start
    finally:
        gc.enable()


def test_v2_is_not_slower_than_0_1_x():
    renderer = tf.BuiltinRenderer(grid=GRID)
    legacy_times, v2_times = [], []
    for _ in range(7):  # interleaved, so both see the same machine load
        legacy_times.append(_timed(lambda: _legacy.generate_table(ROWS, COLS, grid_style=GRID)))
        v2_times.append(_timed(lambda: tf.ingest(ROWS, columns=COLS).render(renderer)))
    legacy, v2 = min(legacy_times), min(v2_times)
    assert v2 <= legacy * 1.25, f"v2 {v2:.3f}s vs 0.1.x {legacy:.3f}s ({v2 / legacy:.2f}x)"
