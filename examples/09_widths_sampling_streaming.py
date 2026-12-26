#!/usr/bin/env python
"""Column widths are measured from the data. This example shows the controls around that:

- fitting a whole table to a width (or to the terminal),
- measuring only the first rows of a large table (`sample`),
- streaming: drawing rows as they arrive, before the data ends.
"""
import itertools
import sys
import time

import tableformatter as tf

tf.set_default_grid(tf.FancyGrid())

articles = [
    {"id": 1, "title": "Measuring column widths without reading every row",
     "summary": "Widths come from the widest value in each column. For a table that is too wide for the screen, "
                "the widest columns give way first.", "tags": "layout, widths"},
    {"id": 2, "title": "Streaming", "summary": "Rows are drawn as they arrive.", "tags": "streaming"},
]

# --- by default every column is as wide as its widest value, however wide that makes the table.
print("--- measured widths, no limit (lines cut at 100 characters here for display)")
for line in tf.generate_table(articles).splitlines():
    print(line[:100] + ("…" if len(line) > 100 else ""))
print()

# --- fit the table to a width: the widest columns are narrowed first, and their text wraps.
table = tf.ingest(articles)
table.max_table_width = 80
print("--- table.max_table_width = 80")
print(table.render())

print("--- BuiltinRenderer(width=50) overrides the table's own limit")
print(table.render(tf.BuiltinRenderer(width=50)))

# width="terminal" uses the terminal's width at the moment of drawing (80 when there is no terminal).
print('--- BuiltinRenderer(width="terminal")')
print(table.render(tf.BuiltinRenderer(width="terminal")))

# --- narrowed columns obey their wrap mode, and a column's own width or min_width is respected.
fitted = tf.ingest(articles, ["id", tf.Column("title", min_width=24),
                              tf.Column("summary", wrap_mode=tf.WrapMode.TRUNCATE_END), "tags"])
print("--- width=60 with a truncating summary column and a title column at least 24 wide")
print(fitted.render(tf.BuiltinRenderer(width=60)))

# --- a table that cannot fit (more columns than characters) is narrowed to one character per column, no further.
print("--- 12 columns in a width of 20: narrowed as far as possible, never an error")
print(tf.ingest([tuple(f"value{n}" for n in range(12))]).render(tf.BuiltinRenderer(width=20)))


# --- sampling: measure only the first N rows. Later rows are fitted to the widths already found.
def readings(count):
    for n in range(count):
        yield {"n": n, "reading": "ok" if n != 6 else "sensor returned an unusually long diagnostic message"}


print("--- tf.ingest(rows, sample=5): widths from the first 5 rows; row 6 wraps to fit")
print(tf.ingest(readings(8), sample=5).render())
print("--- the same without sample: every row is measured")
print(tf.ingest(readings(8)).render())


# --- streaming: tf.stream() yields the table in pieces. The first piece is the header and the first `sample`
# rows; then one piece per row as it arrives; then the bottom border.
def slow_source():
    for n in itertools.count(1):
        if n > 7:
            return
        time.sleep(0.15 if sys.stdout.isatty() else 0)   # pretend the data takes time to arrive
        yield {"n": n, "square": n * n, "note": "x" * (n if n < 6 else 30)}


print("--- tf.stream(generator, sample=3): rows appear as they are produced")
for chunk in tf.stream(slow_source(), sample=3):
    sys.stdout.write(chunk)
    sys.stdout.flush()
print()

# Every chunk is whole lines; joined, they equal the sampled render of the same rows.
chunks = list(tf.stream(slow_source(), sample=3))
print(f"--- {len(chunks)} chunks: 1 for the header and sample, 4 for the later rows, 1 for the bottom border")
print("    identical to tf.ingest(rows, sample=3).render():",
      "".join(chunks) == tf.ingest(list(slow_source()), sample=3).render())

# --- streaming takes the same options: columns, grid, formatters, colours, a width.
print("--- tf.stream() with columns, a type formatter, a row colour and a width limit")
events = (tf.Row(("upload", size), text_color="\x1b[31m") if size > 10 ** 9 else ("upload", size)
          for size in (512, 2048, 5 * 10 ** 9, 123456))
for chunk in tf.stream(events, ["Event", "Size"], sample=2, formatters={int: tf.FormatBytes()}, width=30,
                       grid_style=tf.FancyGrid()):
    sys.stdout.write(chunk)
print()

# --- a stream shorter than the sample, and an empty one.
print("--- a stream of one row; an empty stream with columns; an empty stream without")
sys.stdout.write("".join(tf.stream(iter([("only", "row")]), ["A", "B"])))
sys.stdout.write("".join(tf.stream(iter([]), ["A", "B"])))
print(repr("".join(tf.stream(iter([])))))
