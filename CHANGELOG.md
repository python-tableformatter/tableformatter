## 1.0.0 (unreleased)
tableformatter 1.0 is a rewrite around one idea: hand it almost any Python data and get a sensible table, then
adjust the formatting. The 0.1.x API still works. Requires Python 3.10 or later.

The documentation and examples now import the package as `tfmt` (`import tableformatter as tfmt`), because
`tf` is the usual name for TensorFlow (#45). This is a convention only: any alias works.

* New
    * Guessing for most containers and objects: lists of dicts, dataclasses, attrs classes, pydantic models,
      NamedTuples and plain objects; dicts of lists, of values, of dicts and of objects; single objects and
      values; generators, sets and other iterables; rows of mixed kinds in one table
    * `tfmt.ingest()` returns a public table model (`Table`, `Column`, `Row`, `Cell`, `Style`) that can be
      inspected and changed before it is drawn with `table.render()`
    * Self-describing classes: `Annotated[..., tfmt.Col(...)]`, a `"tableformatter"` key in field metadata,
      `@tfmt.column`, and a `__tableformatter__` class attribute; standard signals from dataclasses, attrs and
      pydantic (`repr=False`, `title`, `description`, `exclude`, computed fields) are read too
    * Type formatters: `tfmt.register_formatter(type, function)` and `Table.formatters`. A formatter for a class
      serves its subclasses, except that `int` does not serve `bool`, and `int` and `str` do not serve enums
    * Nested values: `nesting="flatten"` or `"nested"` on a column, `Table.nesting_depth`, `Table.flatten()`
    * Accessors are public (`tfmt.NameAccessor`, `tfmt.KeyAccessor`, `tfmt.CallableAccessor`...) for columns that
      read their value in a way of your own
    * `Table.transpose()`; transposed tables keep row colours and formatters
    * Fit a table to a width: `Table.max_table_width`, `BuiltinRenderer(width=N)` or `width="terminal"`
    * `sample=N` measures only the first N rows of a large table
    * Drawing is about twice as fast as 0.1.x (#22); `benchmarks/compare.py` times it against 0.1.x and against
      tabulate, prettytable, texttable and Rich
    * `tfmt.stream()` draws rows as they arrive
    * Formatters may look at their whole column first: give one a `for_column(values)` method, or subclass
      `tfmt.ColumnFormatter`. `tfmt.AlignDecimal()` is built on it and lines numbers up on the decimal point
    * A `tfmt` command (also `python -m tableformatter`) draws JSONL, JSON, CSV, TSV or aligned text from a file
      or standard input, including live streams
    * Optional Rich renderer: `pip install tableformatter[rich]`, then `tfmt.RichRenderer()` or `tfmt.to_rich()`
    * `tfmt.InnerGrid`; `tfmt.Palette` and `BuiltinRenderer(palette=...)` for colours without global state
    * Your own guessing rules: `tfmt.register_handler()`, `tfmt.register_inspector()`
    * `min_width` for columns; per-cell styles and formatters
    * `generate_table()` and `TableFormatter` accept `renderer=`
* Changed on purpose: input given with **no columns**

    | Input | 0.1.x | 1.0 |
    |---|---|---|
    | list of dicts | keys shown as cell values, no header | keys as headers, values in cells |
    | list of namedtuples | positions, no header | field names as headers |
    | list of strings | one character per column | one value column |
    | dict of strings | keys as columns, one character per row | key/value rows |
    | dict of unequal-length lists | keys as columns, short ones padded | one row per key |

    * A dict with any plain value (a record, like a JSON object) is drawn as key/value rows, the keys as a
      header column
    * A dict of dicts or objects is drawn one row per key, the key as a header column
    * A list of objects that are not iterable is read by attributes and properties (0.1.x raised an error)
    * A list of plain values under one column name fills that column (0.1.x raised an error)
    * In `generate_table()`, a column with `attrib=` beside plain column names reads dict and object rows by
      that name, and a `tfmt.Row` wrapping one dict or object is read by name too (0.1.x showed the dict's keys,
      or its text, as values)
    * A numpy array of three or more dimensions has a row per first index and an array in each cell
    * A pandas DataFrame keeps each column's own type (0.1.x showed the integers of a mixed frame as `1.0`)
    * Numbers (int, float, `Decimal`) in a column line up on the decimal point in guessed tables and in
      `tfmt.ingest()`; whole numbers are right-justified. `table.default_formatters = False` turns it off
    * An Enum value shows its name (`RED`, not `Color.RED`) in guessed tables and in `tfmt.ingest()`. Calls to
      `generate_table()` that give columns still show `Color.RED`
    * A list of pandas Series (rows of `DataFrame.iterrows()`) is read by index label; a Series on its own is
      drawn as label/value rows
    * A `tfmt.Row` with options is no longer counted as having one extra column
    * Colour codes inside text that wraps are kept whole, and each wrapped line carries its colour and ends with
      a reset, so a coloured value no longer bleeds into the cells beside it (#48; approach from #51 by
      DBrotkatze)
    * Truncated text is cut by display width, so wide (East Asian) characters no longer overflow a truncated
      column
    * `tfmt.Row('abc')` holds one value, `'abc'`
    * Empty data draws nothing (an empty string)
* Changed on purpose: other
    * A plain column name selects the dict key or attribute of that name when any row has it; otherwise it
      labels a position, as before. On objects that cannot be indexed or iterated, 0.1.x raised an error
    * Headers that contain line breaks are split into lines (0.1.x drew a broken grid)
    * A row or cell colour given as an escape sequence is always reset at the end of the cell, also when no
      colour library is active (0.1.x let the colour run on)
    * A row colour that is an empty string adds no reset code
    * A row tagger may return `None` for "no options" (0.1.x raised an error)
    * Transposed tables: with the header hidden, the first column is no longer right-aligned; with
      `row_show_header` and a grid that hides headers (`SparseGrid`), the header row is hidden; some transposed
      tables with row options that raised `IndexError` in 0.1.x are now drawn
    * The colour constants of `colored` are empty when output is not a terminal, as that library decides
    * `tfmt.Column(...)` and `tfmt.Row(...)` are objects of their own classes. In 0.1.x a `Column` was a
      `(name, options)` tuple and a `Row` was a tuple, so code that unpacked, indexed or compared them must
      use their attributes instead (`column.header`, `row.values`)
    * In a transposed table the heading cells keep their own look: a column's width limit, truncation and
      colour apply to its data only
    * Assigning to `tfmt.DEFAULT_GRID` has no effect; use `tfmt.set_default_grid()`
    * `attrib=` prefers an attribute to a dict key of the same name in `generate_table()` and `TableFormatter`,
      as in 0.1.x; `tfmt.ingest()` prefers the key
    * Python 3.10 or later is required
* Internal
    * The single 0.1.x module is replaced by a package: `model`, `ingest`, `describe`, `formatting`, `render`,
      `compat`, `stream`. The 0.1.x implementation is kept in the test suite and every 0.1.x-style call in the
      tests is compared with it

## 0.1.6 (April 9, 2021)
* Bug Fixes
    * Fixed exception when handling row objects that are iterable but are not numerically indexable sequences

## 0.1.5 (April 27, 2020)
* Bug fixes
    * Fixes issue with handling namedtuples as row ojbects
* Documentation
    * Added examples for writing terminal escape sequences to a file

## 0.1.4 (August 12, 2019)
* Bug fixes
    * Fix colors getting messed up when using the colored library
    * Fix issue wrapping text with wide-display unicode characters
* Enhancements
    * Added support for dictionaries as row objects. attrib will be used as the column key
    * Changed default colored row BG color to be 50% gray
        * So it is equally visible on black and white backgrounds

## 0.1.3 (August 18, 2018)
* Improved support for Pandas DataFrame, Numpy RecordArray, and dict tabular data types 

## 0.1.2 (June 29, 2018)
* Enabled ability to chain obj_formatter with formatter
* Improved API for specifying per-row text color in the table 

## 0.1.1 (June 25, 2018)
* Correcting incorrectly packaged 0.1.0

## 0.1.0 (June 25, 2018)
* Unit tests added with automated testing integrated
* Multiple examples added 
* Fixed some bugs related to table transpose

## 0.0.1 (June 23, 2018)
* Initial release of TableFormatter
