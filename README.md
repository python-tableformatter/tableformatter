# tableformatter: hand it your data, get a table
[![Latest Version](https://img.shields.io/pypi/v/tableformatter.svg?style=flat-square&label=latest%20stable%20version)](https://pypi.org/project/tableformatter/)

tableformatter turns Python data into a formatted text table. You do not have to pick your objects apart first:
give it a list of dicts, a dict of lists, dataclasses, pydantic models, namedtuples, a DataFrame, a generator of
your own objects, or a mix of them, and it works out sensible rows and columns. Then adjust whatever the guess
got wrong: headers, widths, wrapping, alignment, colours, value formatting, grid style.

```Python
import tableformatter as tfmt

people = [{"name": "Alice", "age": 30}, {"name": "Bob", "city": "Rome"}]
print(tfmt.generate_table(people, grid_style=tfmt.FancyGrid()))
```
```
╔═══════╤═════╤══════╗
║ name  │ age │ city ║
╠═══════╪═════╪══════╣
║ Alice │ 30  │      ║
╟───────┼─────┼──────╢
║ Bob   │     │ Rome ║
╚═══════╧═════╧══════╝
```

It also installs a [`tfmt` command](#command-line) that draws JSON, CSV or the output of other commands:
```
$ ps | tfmt -g fancy
╔═════════╤═══════╤══════════╤══════╗
║     PID │ TTY   │ TIME     │ CMD  ║
╠═════════╪═══════╪══════════╪══════╣
║    1234 │ pts/0 │ 00:00:01 │ bash ║
╟─────────┼───────┼──────────┼──────╢
║   98765 │ pts/0 │ 00:00:00 │ ps   ║
╚═════════╧═══════╧══════════╧══════╝
```

[![tableformatter in seven short examples](tf.gif)](examples)

## Main features
- **Guessing.** Most container shapes and most kinds of object become a table with one call.
- **Self-describing classes.** A class can state its own headers, formatters and column order once, where it is
  defined. What dataclasses, attrs and pydantic already say about a field is used too.
- **Formatting control.** Per-column and per-type formatters; widths, wrapping and truncation; alignment; row and
  cell colours; four grid styles and your own; transposed tables.
- **Nested data.** Show a nested value as text, flatten it into columns, or draw it as a table inside its cell.
- **Sizing.** Column widths are measured for you. Fit a table to a width or to the terminal. Measure only a
  sample of a large table. Stream rows as they arrive.
- **A table model.** `tfmt.ingest()` returns a `Table` of columns, rows and cells that you can inspect and change
  before drawing.
- **A command.** `tfmt` draws JSONL, JSON, CSV, TSV or aligned text from a file or a pipe.
- **Renderers.** The built-in text renderer, or [Rich](https://github.com/Textualize/rich) as an optional extra.
- Wide (East Asian) characters, emoji and text that already contains colour codes are measured correctly.
- Code written for tableformatter 0.1.x keeps working. See [what changed](#upgrading-from-01x).

## Installation
```Bash
pip install tableformatter            # the only dependency is wcwidth
pip install tableformatter[rich]      # with the optional Rich renderer
```
Installing also puts the [`tfmt` command](#command-line) on your path. To use the command without adding the
package to a project, `pipx install tableformatter` installs it on its own, and `uvx --from tableformatter tfmt`
runs it once.

Python 3.10 or later. For colour, install [colorama](https://github.com/tartley/colorama) or
[colored](https://github.com/dslackw/colored); if both are present, `colored` is used.

## Examples
The [examples](examples) directory has one runnable program per topic, and what each prints is saved in
[examples/output](examples/output). Reading them in order is the quickest tour:

| Program | Shows |
|---|---|
| `01_hand_it_anything.py` | every input shape and the table it becomes |
| `02_objects_and_classes.py` | dataclasses, attrs, pydantic, NamedTuples, plain classes, picking columns by name |
| `03_self_describing_classes.py` | `Annotated[..., tfmt.Col()]`, field metadata, `@tfmt.column`, `__tableformatter__` |
| `04_columns_and_formatting.py` | widths, wrap modes, alignment, formatters, row and cell options |
| `05_type_formatters.py` | formatting by value type, globally or per table |
| `06_nested_data.py` | flattening and nested tables |
| `07_table_model_and_transpose.py` | editing the `Table`, transposing it |
| `08_grids_and_colors.py` | grid styles, your own grid, colours and palettes |
| `09_widths_sampling_streaming.py` | fitting to a width, sampling, streaming |
| `10_rich_renderer.py` | drawing with Rich |
| `11_legacy_0_1_x_api.py` | the 0.1.x API, still supported |
| `12_edge_cases.py` | empty, ragged, mixed, misbehaving and self-referencing input |
| `13_command_line.py` | the `tfmt` command |

## What it guesses
With no `columns` argument:

| You pass | You get |
|---|---|
| a list (or any iterable) of tuples or lists | one row each; positions are columns; no header |
| a list of dicts | keys are headers; a row without a key has a blank cell |
| a list of dataclasses, attrs classes, pydantic models, NamedTuples | declared fields are headers, in declared order |
| a list of other objects | public attributes, then properties |
| a list of plain values (strings, numbers, dates) | one column |
| a dict of equal-length lists | a table by columns; keys are headers |
| a dict with plain values | one row per key: key, value |
| a dict of dicts or objects | one row per key; the key is a header column |
| a pandas DataFrame, a numpy array or record array | as it looks (past two dimensions, each cell holds an array) |
| one object, one value | a table with one row |
| rows of different kinds | one table; columns of the same name are shared |

Guessing is safe: it never calls a method of your objects, a property that raises is a blank cell, and strings
are never split into characters. `None` is a blank cell. Add your own rules with `tfmt.register_handler()` (for a
container type) and `tfmt.register_inspector()` (for a row type).

## Choosing and formatting columns
A column is a header string or a `tfmt.Column`. A plain name selects the dict key or attribute of that name; over
tuples it is just the header for that position.

```Python
columns = [
    tfmt.Column("Item", width=10, wrap_mode=tfmt.WrapMode.TRUNCATE_END),
    tfmt.Column("Stock", formatter=tfmt.FormatCommas(), cell_halign=tfmt.ColumnAlignment.AlignRight),
    tfmt.Column("Price", formatter=lambda price: f"${price:,.2f}", cell_halign=tfmt.ColumnAlignment.AlignRight),
    tfmt.Column("Notes", width=28, wrap_mode=tfmt.WrapMode.WRAP_WITH_INDENT, wrap_prefix="  "),
]
print(tfmt.generate_table(rows, columns, grid_style=tfmt.FancyGrid()))
```
```
╔════════════╤═══════════╤═══════════╤══════════════════════════════╗
║ Item       │ Stock     │ Price     │ Notes                        ║
╠════════════╪═══════════╪═══════════╪══════════════════════════════╣
║ Widget     │ 1,234,567 │     $0.50 │ A small part used in the     ║
║            │           │           │   assembly of larger parts,  ║
║            │           │           │   shipped in boxes of twelve ║
╟────────────┼───────────┼───────────┼──────────────────────────────╢
║ Sprocket   │        98 │    $12.25 │ Toothed wheel                ║
╟────────────┼───────────┼───────────┼──────────────────────────────╢
║ Flux capa… │         3 │ $1,955.11 │ Requires 1.21 gigawatts      ║
╚════════════╧═══════════╧═══════════╧══════════════════════════════╝
```

`tfmt.Column` options: `header`, `width` (maximum), `min_width`, `attrib` (the attribute or key to read; a method
named here is called), `obj_formatter` (a function of the whole row object), `formatter` (a function of the
value), `wrap_mode`, `wrap_prefix`, `cell_padding`, `cell_halign`, `cell_valign`, `header_halign`,
`header_valign`, `nesting`, `style`.

Wrap modes: `WRAP`, `WRAP_WITH_INDENT`, `TRUNCATE_END`, `TRUNCATE_FRONT`, `TRUNCATE_MIDDLE`, `TRUNCATE_HARD`.

Rows: wrap a row in `tfmt.Row(..., text_color=...)`, or pass `row_tagger=function` to decide per row.

### Formatting by type
```Python
tfmt.register_formatter(datetime.datetime, lambda d: d.strftime("%d %b %H:%M"))   # every table
table.formatters[decimal.Decimal] = lambda d: f"{d:,.2f}"                       # this table only
```
For each cell the first of these that exists is used: the cell's formatter, the column's formatter, the table's
formatter for the value's type, the global formatter for the type, the nesting mode, `str()`. A formatter for a
class serves its subclasses; the most specific class wins. Two exceptions avoid surprises: an `int` formatter
does not format `True` and `False`, and an `int` or `str` formatter does not format enum members; register one
for `bool`, `enum.Enum` or the enum class instead. `tfmt.FormatBytes()` and `tfmt.FormatCommas()` are included.

**Numbers line up on the decimal point.** In guessed tables and `tfmt.ingest()`, ints, floats and `Decimal`s in
a column are padded so their points line up; whole numbers come out right-justified. No digit is changed.
```
║ price  ║
║ 12.5   ║
║  3     ║
║  0.125 ║
```
This is `tfmt.AlignDecimal()`, a built-in default for those types. Use it on any column
(`tfmt.Column("price", formatter=tfmt.AlignDecimal())`, also for numbers held as text), turn it off for a column
with `formatter=str`, or for a table with `table.default_formatters = False`. Tables drawn by 0.1.x-style calls
that pass columns are not affected.

**Formatters that look at their whole column.** `AlignDecimal` is built on a hook any formatter can use: give
it a `for_column(values)` method, and before the table is drawn it is called once per column with the values it
is about to format there; what it returns formats each one.
```Python
class Share(tfmt.ColumnFormatter):                      # each value as a share of its column's total
    def for_column(self, values):
        total = sum(values)
        return lambda value: f"{value / total:.0%}"

tfmt.Column("votes", formatter=Share())
```
A formatter registered for a type gets the values of that type in each column; one object registered for
several types gets them together. With `sample=N` or `tfmt.stream()` it sees the sampled rows only, and later
rows are formatted by what it returned. In a transposed table, and for a single object drawn as fields and
values, a column's values have nothing in common, so each is given alone.

## Self-describing classes
```Python
@dataclasses.dataclass
class File:
    name: Annotated[str, tfmt.Col("File name", width=16, wrap_mode=tfmt.WrapMode.TRUNCATE_MIDDLE)]
    size: Annotated[int, tfmt.Col("Size", formatter=tfmt.FormatBytes(), align=tfmt.ColumnAlignment.AlignRight)]
    owner: str = dataclasses.field(default="root", metadata={"tableformatter": {"header": "Owner"}})
    checksum: str = dataclasses.field(default="", repr=False)      # hidden, as from repr()

    @property
    @tfmt.column("Kind")
    def kind(self):
        return self.name.rsplit(".", 1)[-1]

print(tfmt.generate_table(files, grid_style=tfmt.FancyGrid()))
```
```
╔══════════════════╤═══════════╤═══════╤══════╗
║ File name        │      Size │ Owner │ Kind ║
╠══════════════════╪═══════════╪═══════╪══════╣
║ annual … v3.pdf  │   3.24 MB │ root  │ pdf  ║
╟──────────────────┼───────────┼───────┼──────╢
║ notes.txt        │ 812.00  B │ eric  │ txt  ║
╚══════════════════╧═══════════╧═══════╧══════╝
```

- `Annotated[T, tfmt.Col(...)]` on a field. `tfmt.Col` options: `header`, `formatter`, `align`, `header_align`,
  `width`, `min_width`, `wrap_mode`, `nesting`, `hidden`, `order`, `description`.
- Field metadata under the key `"tableformatter"` (dataclasses and attrs `metadata`, pydantic
  `json_schema_extra`): the same options as a plain dict, so the module need not import tableformatter.
- `@tfmt.column("Header", ...)` on a property or a method without arguments. A marked method is the only kind
  guessing calls; it can also be asked for by name (`columns=["name", "area"]`).
- A class attribute `__tableformatter__ = {"include": [...], "exclude": [...], "order": [...],
  "columns": {name: options}, "row": {"text_color": colour_or_function}}`. Annotate it `ClassVar[dict]` in a
  dataclass.
- Standard signals are read as well: `repr=False`, pydantic `title`, `description`, `exclude`, computed
  fields and extra values (`extra="allow"`), the public name of a private attrs field (`_x` is headed `x`),
  `__match_args__`, class annotations.

A misspelt key or option raises `TypeError` naming the class and field. After changing a class's annotations
at run time, call `tfmt.clear_cache()`.

Columns given at the call win over all of these. `tfmt.ingest(..., annotations=False, standard_signals=False,
properties=False)` turns each source off.

## Nested data
```Python
tfmt.Column("address", nesting="flatten")    # address.city, address.zip become columns
tfmt.Column("address", nesting="nested")     # a table inside the cell
table.nesting_depth = 1                    # nest every container value, to this depth
table.flatten("address")                   # flatten after the fact (a header, a position or the Column);
                                           # returns the new columns
```
```
╔══════╤══════════════╤═══════════════════╗
║ id   │ customer     │ items             ║
╠══════╪══════════════╪═══════════════════╣
║ 1001 │ name ║ Ann   │ sku │ qty │ price ║
║      │ tier ║ gold  │ ────┼─────┼────── ║
║      │              │ W-1 │ 2   │   9.5 ║
║      │              │ S-9 │ 1   │ 120.0 ║
╟──────┼──────────────┼───────────────────╢
║ 1002 │ name ║ Bo    │ sku │ qty │ price ║
║      │ tier ║ basic │ ────┼─────┼────── ║
║      │              │ W-1 │ 12  │ 9.5   ║
╚══════╧══════════════╧═══════════════════╝
```
The default is `str()` of the value. Depth is a bound, so data that contains itself is safe. When a flattened
column holds a plain value in some rows (a number where others have a dict), those values stay in a column with
the original header, beside the new ones.

## The table model
```Python
table = tfmt.ingest(data, columns=None)     # the same guessing as generate_table, but returns a Table
table.columns[0].header = "Server"
table.columns[2].formatter = tfmt.FormatBytes()
table.rows.sort(key=lambda row: row.item["memory"])
table.rows[0].style = tfmt.Style(text_color=tfmt.TableColors.TEXT_COLOR_RED)
table.rows[0].cell(table.columns[1]).style = tfmt.Style(cell_halign=tfmt.ColumnAlignment.AlignRight)
table.style = tfmt.Style(max_width=30)       # options for every column
table.show_header = False                  # None (automatic), True or False
table.row_header = True                    # draw the first column as headers
print(table.transpose().render())          # a new Table with rows and columns swapped
```
Style precedence, most specific first: cell, row, column, table, built-in defaults. Padding belongs to a whole
column, so it is read from the column and the table only. `tfmt.generate_table(..., transpose=True)` is the
one-call form of transposing. The style of a `row_header` column does not travel into the transposed table:
its cells become headers there.

A column reads its value through an accessor. `tfmt.Column("Total", accessor=tfmt.CallableAccessor(function))`
sets one directly; `tfmt.NameAccessor`, `tfmt.KeyAccessor`, `tfmt.IndexAccessor`, `tfmt.AttrAccessor`,
`tfmt.ItemAccessor` and `tfmt.ChainAccessor` are the others, and any object with a `get(item)` method that is
hashable will do.

## Widths, sampling and streaming
```Python
table.max_table_width = 80                               # the widest columns are narrowed first, and wrap
table.render(tfmt.BuiltinRenderer(width="terminal"))       # or a number; overrides the table's setting

tfmt.ingest(rows, sample=100)                              # measure the first 100 rows only

for chunk in tfmt.stream(row_source, sample=20):           # draw rows as they arrive
    sys.stdout.write(chunk)
```
Text containing colour codes wraps by its visible width, and each wrapped line keeps its colour. One limit when
columns get very narrow: a table nested in a cell is never narrowed, so its column keeps the nested table's
width.

**Speed.** Drawing is about twice as fast as 0.1.x. Measured on one machine with Python 3.11, six columns of
text and numbers, full grid:

| | 10,000 rows | 200,000 rows |
|---|---|---|
| tableformatter 1.0, `generate_table()` with columns | 0.15 s | 4.5 s |
| tableformatter 1.0, `ingest()` with numbers aligned | 0.19 s | 5.0 s |
| tableformatter 1.0, `stream()` | 0.24 s | 5.0 s |
| tableformatter 0.1.x | 0.32 s | 7.7 s |
| tabulate, `fancy_grid` (with `disable_numparse`) | 0.36 s (0.17 s) | 8.1 s (4.1 s) |
| prettytable | 0.29 s | 6.1 s |
| texttable | 0.76 s | 16 s |
| Rich | 4.6 s | not run |

The libraries do not do the same work, so take this as a rough guide; [benchmarks/compare.py](benchmarks/compare.py)
runs it on your machine. Plain one-line text with no width limit is the fast case; wrapping, wide characters and
colour codes inside cells cost more.

`sample` and `tfmt.stream()` are about memory and about seeing the first rows sooner; most of the time goes into
formatting and drawing each row, so sampling makes a large table only a little faster to draw in full.

`tfmt.stream()` reads the first `sample` rows to settle the columns and widths, draws them, then draws each later
row at once. A later value that is wider wraps or is truncated; a key first seen after the sample is not a
column. The chunks joined together are exactly the sampled render. `tfmt.stream()` takes `columns`, `grid_style`,
`palette`, `width`, `style`, `formatters`, `nesting_depth`, `row_header` and `show_header`.

## Grids and colours
`tfmt.AlternatingRowGrid()` (the default: shaded alternate rows), `tfmt.FancyGrid()`, `tfmt.SparseGrid()`,
`tfmt.InnerGrid()`; subclass `tfmt.Grid` for your own. Pass one as `grid_style=`, or call
`tfmt.set_default_grid(grid)`.

Colours are escape-sequence strings. `tfmt.TableColors.TEXT_COLOR_RED` (and `_GREEN`, `_BLUE`, `_YELLOW`,
`_WHITE`) come from the installed colour library; choose it with `tfmt.TableColors.set_color_library("colorama")`
(or `"colored"`, `"none"`). For one renderer only: `tfmt.BuiltinRenderer(grid=..., palette="none")` or
`palette=tfmt.Palette(...)`.

## Rich
```Python
print(table.render(tfmt.RichRenderer(box=rich.box.ROUNDED)))    # a string
console.print(tfmt.to_rich(table, title="People"))              # a rich.table.Table for your own Console
```
Headers, alignment, widths, truncation, formatters, row colours and nested tables carry over. Rich has no
equivalent of the built-in grid classes (use its `box`), the wrap indent prefix, front or middle truncation,
`sample`, or padding per column (the largest is used for all). `RichRenderer(width=N)` limits the width, as
does the table's `max_table_width`; with neither, the table is as wide as its content. A table from `to_rich()`
is as wide as your Console allows. `import tableformatter` never imports Rich.

## Command line
Installing the package adds a `tfmt` command (also `python -m tableformatter`). It reads a file or standard
input and draws a table:
```
tfmt data.csv
tail -f app.jsonl | tfmt --flatten
kubectl get pods | tfmt
curl -s https://example.org/items.json | tfmt -c id,name,price
```
It is a convenience for looking at data, not a data tool: to filter, sort or compute, use `jq`, Miller or
similar first and pipe the result in.

**Input.** The format is guessed from the first line; `-f` names it.

| Format | Input |
|---|---|
| `jsonl` | one JSON value per line. Columns are the union of the keys |
| `json` | one whole JSON document of any shape the library can guess; a single object is drawn as fields and values, and an object that only wraps an array of records (`{"items": [...]}`) is drawn as those records |
| `csv`, `tsv` | delimited text; `-d ';'` sets another delimiter |
| `columns` | aligned text such as `ps`, `df` or `kubectl` print: cut at the blank gaps that run down every line |
| `words` | each line split on spaces (never guessed: ask with `-f words`) |

The first line of delimited and aligned text names the columns unless `--no-header` is given. `--skip N`
ignores the first N lines, for tools that print a summary before their table (`top -bn1 | tfmt --skip 6`). In
aligned text, a line that only draws a rule (`-----  ----`) is left out, and a rule of several strokes under the
header marks out the columns exactly. JSON values are
shown as JSON spells them (`true`, `1e3`, an empty cell for `null`). Nested values print as JSON text;
`--flatten` turns nested objects into `parent.child` columns, and `--nested` or `--depth N` draws them as
tables inside their cells (which reads all input first).

**Files and live streams.** `tfmt` reads rows until it has 1000 (`--sample N`), or input ends, or input goes
quiet for a moment. It draws those, then draws each later row as it arrives, at the same widths. So a file is
measured whole and `tail -f` shows rows at once, with no mode to choose. Columns are fixed by that first batch:
a field first seen later is not drawn, and a note on standard error says so when input ends. `-c` names the
columns in advance; `--all` reads everything before drawing.

**Output.** `-c a,b,c` chooses and orders columns. `-g fancy|alternating|sparse|inner` chooses the grid. `-w N`
limits the width; writing to a terminal, the terminal's width is the default. `--max-col-width N` and
`--wrap wrap|truncate|truncate-middle|truncate-front` control long values. `--transpose` draws one column per
record. `--hide-header` leaves the header out. Columns whose values all look like numbers are right-aligned with their decimal points lined up;
values are never changed. `--color auto|always|never`.

**Common tools.** What worked when tried against real output on Linux:

| Command | How |
|---|---|
| `ps`, `ps aux`, `df -h`, `free -h`, `lsblk`, `docker ps`, `systemctl list-units`, `pip list` | `... \| tfmt` |
| `ip -j addr`, `lsblk -J`, `journalctl -o json` | `... \| tfmt`, with `-c` to pick fields |
| `gh run list`, `git log --pretty=format:'%h%x09%an%x09%s'` (tab-separated) | `... \| tfmt --no-header` |
| `ls -l`, `du -s *`, `wc -l *`, `ip -br addr` (no header line) | `... \| tfmt --no-header` (`ls -l` is recognised without it) |
| `top -bn1`, `w`, `dpkg -l` (summary lines first) | `... \| tfmt --skip 6`, `--skip 1`, `--skip 3` |
| `/etc/passwd`, `env` | `tfmt -d : --no-header`, `tfmt -d = --no-header` |
| `mount` | `... \| tfmt -f words --no-header` |

Aligned text has no real structure, so the columns are a guess. It goes wrong when a tool's header words do not
sit over their values (`vmstat`, `ss -tln`, newer `docker images`) and for output that is prose more than a
table (`lscpu`, `git branch -vv`). Where a tool can print JSON or tab-separated text, that is the reliable
route.

A line that cannot be read ends the run with status 1, after the rows before it are drawn; `--skip-invalid`
ignores such lines and reports how many. `tfmt --help` lists every option.

Output to a pipe or a file is UTF-8 when the locale's own encoding cannot write the grid characters (Windows
code pages, `LANG=C`).

## Upgrading from 0.1.x
The 0.1.x API is unchanged: `generate_table()`, `Column`, `(name, options)` tuples with `COL_OPT_*` keys, `Row`,
row taggers, `use_attribs`, and the `TableFormatter` class. Calls that pass `columns` draw what they drew
before. The 0.1.x example programs are kept in [examples/legacy_api](examples/legacy_api).

With **no columns given**, these inputs are now read differently, on purpose:

| Input | 0.1.x | 1.0 |
|---|---|---|
| list of dicts | keys shown as cell values, no header | keys as headers, values in cells |
| list of namedtuples | positions, no header | field names as headers |
| list of strings | one character per column | one value column |
| dict of strings | keys as columns, one character per row | key/value rows |
| dict of unequal-length lists | keys as columns, short ones padded | one row per key |

And a plain column name now selects the dict key or attribute of that name when any row has it (0.1.x treated
names as labels for positions). One 0.1.x rule is kept only in `generate_table()` and `TableFormatter`: there,
`attrib=` prefers an attribute of the row to a dict key of the same name, while `tfmt.ingest()` prefers the key.
The full list of differences is in [CHANGELOG.md](CHANGELOG.md).

## License
MIT. See [LICENSE](LICENSE).
