#!/usr/bin/env python
"""Time tableformatter against 0.1.x and against other table libraries, on the same rows.

    uv run --with tabulate --with prettytable --with texttable --with rich python benchmarks/compare.py [ROWS]

Each library draws the same table (six columns of text, whole numbers and decimals) with a full box-drawing
grid or its nearest equivalent, to a string. The best of several runs is reported, as a time and as a multiple
of the fastest. Python's garbage collector is left on, as it is in real programs: for large tables it is a
large part of every library's time. Libraries that are not installed are left out, and Rich is left out above
50,000 rows, where one run takes over a minute. The libraries do not do identical work (some align numbers,
some measure wide characters, some wrap), so read the numbers as a rough guide.
"""
import gc
import io
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / "tests"))

import tableformatter as tfmt

COUNT = int(sys.argv[1]) if len(sys.argv) > 1 else 10_000
HEADERS = ["id", "name", "city", "score", "ratio", "note"]
ROWS = [(i, f"name {i}", ("Oslo", "Rome", "Reykjavík")[i % 3], i * 7 % 1000, i / 7, "some text of ordinary length")
        for i in reversed(range(COUNT))]  # widest values first, so that streaming does not have to wrap later rows
DICTS = [dict(zip(HEADERS, row, strict=True)) for row in ROWS]


def best(func, runs=5 if COUNT <= 50_000 else 3):
    times = []
    for _ in range(runs):
        gc.collect()
        start = time.perf_counter()
        func()
        times.append(time.perf_counter() - start)
    return min(times)


def candidates():
    grid = tfmt.FancyGrid()
    plain = tfmt.BuiltinRenderer(grid=grid, palette="none")
    yield "tableformatter: generate_table, columns given", lambda: tfmt.generate_table(ROWS, HEADERS, grid_style=grid)
    yield "tableformatter: ingest (numbers aligned)", lambda: tfmt.ingest(ROWS, HEADERS).render(plain)
    yield "tableformatter: ingest, list of dicts", lambda: tfmt.ingest(DICTS).render(plain)
    yield "tableformatter: stream", lambda: sum(map(len, tfmt.stream(iter(ROWS), HEADERS, grid_style=grid, palette="none")))
    try:
        import oracle
        yield "tableformatter 0.1.x", lambda: oracle.generate_table(ROWS, HEADERS, grid_style=grid)
    except ImportError:
        pass
    try:
        import tabulate
        yield "tabulate (fancy_grid)", lambda: tabulate.tabulate(ROWS, HEADERS, tablefmt="fancy_grid")
        yield "tabulate (fancy_grid, numbers not parsed)", lambda: tabulate.tabulate(
            ROWS, HEADERS, tablefmt="fancy_grid", disable_numparse=True)
    except ImportError:
        pass
    try:
        import prettytable

        def pretty():
            table = prettytable.PrettyTable(HEADERS)
            table.set_style(prettytable.TableStyle.DOUBLE_BORDER)
            table.add_rows(ROWS)
            return table.get_string()
        yield "prettytable (double border)", pretty
    except ImportError:
        pass
    try:
        import texttable

        def text():
            table = texttable.Texttable(max_width=0)
            table.header(HEADERS)
            table.add_rows(ROWS, header=False)
            return table.draw()
        yield "texttable", text
    except ImportError:
        pass
    try:
        if COUNT > 50_000:
            raise ImportError
        import rich.console
        import rich.table

        def with_rich():
            table = rich.table.Table(*HEADERS)
            for row in ROWS:
                table.add_row(*map(str, row))
            console = rich.console.Console(file=io.StringIO(), width=200)
            console.print(table)
        yield "rich", with_rich
    except ImportError:
        pass


def main():
    results = [(name, best(func)) for name, func in candidates()]
    fastest = min(seconds for _, seconds in results)
    print(f"{COUNT:,} rows, {len(HEADERS)} columns, Python {sys.version.split()[0]}\n")
    rows = [(name, f"{seconds:.3f}", f"{seconds / COUNT * 1e6:.1f}", f"{seconds / fastest:.1f}x")
            for name, seconds in sorted(results, key=lambda item: item[1])]
    grid = tfmt.SparseGrid()
    grid.show_header = True
    print(tfmt.generate_table(rows, ["library", "seconds", "µs per row", "relative"], grid_style=grid))


if __name__ == "__main__":
    main()
