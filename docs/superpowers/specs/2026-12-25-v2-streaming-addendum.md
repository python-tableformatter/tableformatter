# tableformatter v2 design addendum: streaming and fitting a table to a width

Date: 2026-12-25
Status: **built on request, not yet reviewed by the owner.** The main design
(`2026-12-08-v2-design.md`) lists streaming as a non-goal for the first release. On 2026-12-25 the owner asked
for a streaming mode to be included in the examples, so it is added here as a separate, additive piece. Nothing
in the main design changes; if the owner decides against it, `tableformatter/stream.py` and its tests can be
removed without touching anything else.

Everything below is a **(call)** by the design author.

## Streaming

**Intent.** Print a table for data that arrives over time or is too large to hold: a generator of log records,
rows from a database cursor. The first rows should appear without waiting for the last.

**The problem.** A table's column widths depend on every cell. Streaming needs them before the data has been
seen.

**Approach chosen: sample, then freeze.** This is the sampling rule already in the main design (opt-in
`sample`, issue #22), applied row by row:

1. Read the first `sample` rows (default 20). Infer the columns and measure the widths from them, exactly as
   `ingest(..., sample=N)` does.
2. Emit the top border, the header and those rows.
3. For each later row, emit it at once, using the frozen widths. A wider value wraps (or is truncated) with the
   column's wrap mode. A key that first appears after the sample is not a column.
4. When the input ends, emit the bottom border.

Approaches set aside: buffering everything (not streaming); re-drawing the table when a wider value arrives
(needs cursor control and breaks when output is piped); fixed widths only (forces the caller to do the
measuring this library exists to do — but it is still available: give every column a `width`).

**API.**

```python
for chunk in tf.stream(rows, columns=None, *, sample=20, grid_style=None, palette=None, ...):
    sys.stdout.write(chunk)
```

- `rows` is any iterable of row items; it is read lazily. Other inputs (a dict, a DataFrame, one object) are
  not streams: they are drawn whole, as one chunk.
- Each chunk is complete lines ending in a newline. Joining all chunks gives the same text as
  `tf.ingest(rows, columns, sample=sample).render(...)`.
- The same ingest options as `ingest` (`properties`, `standard_signals`, `annotations`, `handlers`,
  `inspectors`), plus `formatters`, `nesting_depth`, `style` and `max_table_width` for the table.
- Only the built-in renderer streams. Memory use is the sample plus one row.

**Non-goals.** Transposed streaming; streaming through Rich (Rich has its own `Live`).

## Fitting a table to a width

The main design lists "max table width" among the table options without saying how it works.

- `Table.max_table_width: int | None`. `None` (default) means no limit, as in 0.1.x.
- `BuiltinRenderer(width=...)` overrides it for one renderer: an `int`, or `"terminal"` for the width of the
  terminal at render time.
- When the table would be wider, the widest columns are narrowed first, evenly: every column wider than a common
  cap is cut to that cap, and the cap is the largest that fits. Narrowed columns wrap or truncate by their wrap
  mode. A column is never made narrower than its `min_width`, nor than one character, so a table with very many
  columns can still exceed the limit.
- Grid lines and padding are counted. Colour codes are not (they take no room).
