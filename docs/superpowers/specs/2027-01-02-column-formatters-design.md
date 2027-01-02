# Column-aware formatters and decimal alignment: design

Status: approved by the owner in conversation on 2027-01-02.

## Intent

Numbers in a column should line up on their decimal points, as tabulate and spreadsheets do (issues #20, #37).
The owner does not want a special alignment for one data type; the mechanism must serve cases not yet thought
of. So the feature is a general hook on formatters, and decimal alignment is one formatter built on it.

## Approaches

- **A fourth alignment (`AlignDecimal` in `ColumnAlignment`).** Rejected: it teaches the renderer about one data
  type, and the next such wish needs another renderer change.
- **A look-ahead flag (issue #37): call the same formatter twice, first to observe.** Rejected: a formatter
  registered for a type is shared by many columns and tables, so it would have to keep per-column state itself.
- **A formatter may build a per-column formatter (chosen).** One small hook; no shared state.

## The hook

A formatter may have a method `for_column(values) -> callable`. Before a table is drawn, it is called once per
column with the values it is about to format there, and the callable it returns formats each of them.

- `values` are the raw values (not text) of the rows being measured: all rows, or the first `sample` rows.
  Streamed rows after the sample are formatted by the callable made from the sample.
- A column's own formatter gets every value of its column (None included, as plain formatters do) except cells
  that have a formatter of their own and missing cells.
- A type formatter gets the values in the column that resolve to it. One formatter object registered for
  several types gets them together, so ints and floats in one column are seen as one group.
- A cell's own formatter, and any formatter in a table whose rows are fields rather than records (a transposed
  table; a single object drawn as fields and values), is given each value alone: `for_column([value])`. A
  column of unrelated fields has nothing in common to line up.
- `tfmt.ColumnFormatter` is a small base class: subclasses write `for_column`, and calling the object with one
  value works too. Any object with `for_column` that is also callable is accepted.
- Both renderers (built-in and Rich) honour it, because it lives in the shared resolver.

## `tfmt.AlignDecimal`

Pads numbers with spaces so their decimal points line up. It never changes a digit.

- Placed: text of the form digits, optional `,`/`_` separators, optional fraction, optional `%`, optional sign.
  The part before the point is right-justified to the widest such part; the rest is left-justified.
- Other text from a number (`1e-07`, `nan`, `inf`) is right-justified in the block. None is blank. Text that
  is not a number is returned unchanged. Bools are not numbers here.
- A column of whole numbers comes out right-justified.
- The block sits where the column's alignment puts it (left by default).

## Defaults

`AlignDecimal` is a built-in default formatter for `int`, `float` and `decimal.Decimal`. Built-in defaults
apply to guessed tables and `tfmt.ingest()`; they are already skipped for 0.1.x-style calls that pass columns,
so those stay identical. Opt out per column with `formatter=str`, per table with `default_formatters = False`.

The `tfmt` command uses `AlignDecimal` for its numeric-looking columns and keeps them flush right.

## Non-goals

Changing a column's alignment from a formatter; rounding or unifying the number of decimals.

Added after review: numpy's numbers are aligned by default too (anything that is a `numbers.Real`, except bools
and enum members); padding is by display width, so full-width digits line up; and where a column is too narrow
for its lined-up values, the padding gives way before the value is cut.
