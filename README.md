# tableformatter: hand it your data, get a table
[![Latest Version](https://img.shields.io/pypi/v/tableformatter.svg?style=flat-square&label=latest%20stable%20version)](https://pypi.org/project/tableformatter/)

tableformatter turns Python data into a formatted text table. You do not have to pick your objects apart first:
give it a list of dicts, a dict of lists, dataclasses, pydantic models, namedtuples, a DataFrame, a generator of
your own objects, or a mix of them, and it works out sensible rows and columns. Then adjust whatever the guess
got wrong: headers, widths, wrapping, alignment, colours, value formatting, grid style.

```Python
import tableformatter as tf

people = [{"name": "Alice", "age": 30}, {"name": "Bob", "city": "Rome"}]
print(tf.generate_table(people, grid_style=tf.FancyGrid()))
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

[![Screenshot](tf.png)](https://github.com/python-tableformatter/tableformatter/blob/master/tf.png)

## Main features
- **Guessing.** Most container shapes and most kinds of object become a table with one call.
- **Self-describing classes.** A class can state its own headers, formatters and column order once, where it is
  defined. What dataclasses, attrs and pydantic already say about a field is used too.
- **Formatting control.** Per-column and per-type formatters; widths, wrapping and truncation; alignment; row and
  cell colours; four grid styles and your own; transposed tables.
- **Nested data.** Show a nested value as text, flatten it into columns, or draw it as a table inside its cell.
- **Sizing.** Column widths are measured for you. Fit a table to a width or to the terminal. Measure only a
  sample of a large table. Stream rows as they arrive.
- **A table model.** `tf.ingest()` returns a `Table` of columns, rows and cells that you can inspect and change
  before drawing.
- **Renderers.** The built-in text renderer, or [Rich](https://github.com/Textualize/rich) as an optional extra.
- Wide (East Asian) characters, emoji and text that already contains colour codes are measured correctly.
- Code written for tableformatter 0.1.x keeps working. See [what changed](#upgrading-from-01x).

## Installation
```Bash
pip install tableformatter            # the only dependency is wcwidth
pip install tableformatter[rich]      # with the optional Rich renderer
```
Python 3.10 or later. For colour, install [colorama](https://github.com/tartley/colorama) or
[colored](https://github.com/dslackw/colored); if both are present, `colored` is used.

## Examples
The [examples](examples) directory has one runnable program per topic, and what each prints is saved in
[examples/output](examples/output). Reading them in order is the quickest tour:

| Program | Shows |
|---|---|
| `01_hand_it_anything.py` | every input shape and the table it becomes |
| `02_objects_and_classes.py` | dataclasses, attrs, pydantic, NamedTuples, plain classes, picking columns by name |
| `03_self_describing_classes.py` | `Annotated[..., tf.Col()]`, field metadata, `@tf.column`, `__tableformatter__` |
| `04_columns_and_formatting.py` | widths, wrap modes, alignment, formatters, row and cell options |
| `05_type_formatters.py` | formatting by value type, globally or per table |
| `06_nested_data.py` | flattening and nested tables |
| `07_table_model_and_transpose.py` | editing the `Table`, transposing it |
| `08_grids_and_colors.py` | grid styles, your own grid, colours and palettes |
| `09_widths_sampling_streaming.py` | fitting to a width, sampling, streaming |
| `10_rich_renderer.py` | drawing with Rich |
| `11_legacy_0_1_x_api.py` | the 0.1.x API, still supported |
| `12_edge_cases.py` | empty, ragged, mixed, misbehaving and self-referencing input |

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
are never split into characters. `None` is a blank cell. Add your own rules with `tf.register_handler()` (for a
container type) and `tf.register_inspector()` (for a row type).

## Choosing and formatting columns
A column is a header string or a `tf.Column`. A plain name selects the dict key or attribute of that name; over
tuples it is just the header for that position.

```Python
columns = [
    tf.Column("Item", width=10, wrap_mode=tf.WrapMode.TRUNCATE_END),
    tf.Column("Stock", formatter=tf.FormatCommas(), cell_halign=tf.ColumnAlignment.AlignRight),
    tf.Column("Price", formatter=lambda price: f"${price:,.2f}", cell_halign=tf.ColumnAlignment.AlignRight),
    tf.Column("Notes", width=28, wrap_mode=tf.WrapMode.WRAP_WITH_INDENT, wrap_prefix="  "),
]
print(tf.generate_table(rows, columns, grid_style=tf.FancyGrid()))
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

`tf.Column` options: `header`, `width` (maximum), `min_width`, `attrib` (the attribute or key to read; a method
named here is called), `obj_formatter` (a function of the whole row object), `formatter` (a function of the
value), `wrap_mode`, `wrap_prefix`, `cell_padding`, `cell_halign`, `cell_valign`, `header_halign`,
`header_valign`, `nesting`, `style`.

Wrap modes: `WRAP`, `WRAP_WITH_INDENT`, `TRUNCATE_END`, `TRUNCATE_FRONT`, `TRUNCATE_MIDDLE`, `TRUNCATE_HARD`.

Rows: wrap a row in `tf.Row(..., text_color=...)`, or pass `row_tagger=function` to decide per row.

### Formatting by type
```Python
tf.register_formatter(datetime.datetime, lambda d: d.strftime("%d %b %H:%M"))   # every table
table.formatters[decimal.Decimal] = lambda d: f"{d:,.2f}"                       # this table only
```
For each cell the first of these that exists is used: the cell's formatter, the column's formatter, the table's
formatter for the value's type, the global formatter for the type, the nesting mode, `str()`. A formatter for a
class serves its subclasses; the most specific class wins. Two exceptions avoid surprises: an `int` formatter
does not format `True` and `False`, and an `int` or `str` formatter does not format enum members; register one
for `bool`, `enum.Enum` or the enum class instead. `tf.FormatBytes()` and `tf.FormatCommas()` are included.

## Self-describing classes
```Python
@dataclasses.dataclass
class File:
    name: Annotated[str, tf.Col("File name", width=16, wrap_mode=tf.WrapMode.TRUNCATE_MIDDLE)]
    size: Annotated[int, tf.Col("Size", formatter=tf.FormatBytes(), align=tf.ColumnAlignment.AlignRight)]
    owner: str = dataclasses.field(default="root", metadata={"tableformatter": {"header": "Owner"}})
    checksum: str = dataclasses.field(default="", repr=False)      # hidden, as from repr()

    @property
    @tf.column("Kind")
    def kind(self):
        return self.name.rsplit(".", 1)[-1]

print(tf.generate_table(files, grid_style=tf.FancyGrid()))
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

- `Annotated[T, tf.Col(...)]` on a field. `tf.Col` options: `header`, `formatter`, `align`, `header_align`,
  `width`, `min_width`, `wrap_mode`, `nesting`, `hidden`, `order`, `description`.
- Field metadata under the key `"tableformatter"` (dataclasses and attrs `metadata`, pydantic
  `json_schema_extra`): the same options as a plain dict, so the module need not import tableformatter.
- `@tf.column("Header", ...)` on a property or a method without arguments. A marked method is the only kind
  guessing calls; it can also be asked for by name (`columns=["name", "area"]`).
- A class attribute `__tableformatter__ = {"include": [...], "exclude": [...], "order": [...],
  "columns": {name: options}, "row": {"text_color": colour_or_function}}`. Annotate it `ClassVar[dict]` in a
  dataclass.
- Standard signals are read as well: `repr=False`, pydantic `title`, `description`, `exclude`, computed
  fields and extra values (`extra="allow"`), the public name of a private attrs field (`_x` is headed `x`),
  `__match_args__`, class annotations.

A misspelt key or option raises `TypeError` naming the class and field. After changing a class's annotations
at run time, call `tf.clear_cache()`.

Columns given at the call win over all of these. `tf.ingest(..., annotations=False, standard_signals=False,
properties=False)` turns each source off.

## Nested data
```Python
tf.Column("address", nesting="flatten")    # address.city, address.zip become columns
tf.Column("address", nesting="nested")     # a table inside the cell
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
║      │              │ W-1 │ 2   │ 9.5   ║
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
table = tf.ingest(data, columns=None)     # the same guessing as generate_table, but returns a Table
table.columns[0].header = "Server"
table.columns[2].formatter = tf.FormatBytes()
table.rows.sort(key=lambda row: row.item["memory"])
table.rows[0].style = tf.Style(text_color=tf.TableColors.TEXT_COLOR_RED)
table.rows[0].cell(table.columns[1]).style = tf.Style(cell_halign=tf.ColumnAlignment.AlignRight)
table.style = tf.Style(max_width=30)       # options for every column
table.show_header = False                  # None (automatic), True or False
table.row_header = True                    # draw the first column as headers
print(table.transpose().render())          # a new Table with rows and columns swapped
```
Style precedence, most specific first: cell, row, column, table, built-in defaults. Padding belongs to a whole
column, so it is read from the column and the table only. `tf.generate_table(..., transpose=True)` is the
one-call form of transposing. The style of a `row_header` column does not travel into the transposed table:
its cells become headers there.

A column reads its value through an accessor. `tf.Column("Total", accessor=tf.CallableAccessor(function))`
sets one directly; `tf.NameAccessor`, `tf.KeyAccessor`, `tf.IndexAccessor`, `tf.AttrAccessor`,
`tf.ItemAccessor` and `tf.ChainAccessor` are the others, and any object with a `get(item)` method that is
hashable will do.

## Widths, sampling and streaming
```Python
table.max_table_width = 80                               # the widest columns are narrowed first, and wrap
table.render(tf.BuiltinRenderer(width="terminal"))       # or a number; overrides the table's setting

tf.ingest(rows, sample=100)                              # measure the first 100 rows only

for chunk in tf.stream(row_source, sample=20):           # draw rows as they arrive
    sys.stdout.write(chunk)
```
Known limits when columns get very narrow: the truncating wrap modes count characters, so wide (East Asian)
text can overrun a narrowed column; text containing colour codes is wrapped without regard to them; and a table
nested in a cell is never narrowed, so its column keeps the nested table's width.

`tf.stream()` reads the first `sample` rows to settle the columns and widths, draws them, then draws each later
row at once. A later value that is wider wraps or is truncated; a key first seen after the sample is not a
column. The chunks joined together are exactly the sampled render. `tf.stream()` takes `columns`, `grid_style`,
`palette`, `width`, `style`, `formatters`, `nesting_depth`, `row_header` and `show_header`.

## Grids and colours
`tf.AlternatingRowGrid()` (the default: shaded alternate rows), `tf.FancyGrid()`, `tf.SparseGrid()`,
`tf.InnerGrid()`; subclass `tf.Grid` for your own. Pass one as `grid_style=`, or call
`tf.set_default_grid(grid)`.

Colours are escape-sequence strings. `tf.TableColors.TEXT_COLOR_RED` (and `_GREEN`, `_BLUE`, `_YELLOW`,
`_WHITE`) come from the installed colour library; choose it with `tf.TableColors.set_color_library("colorama")`
(or `"colored"`, `"none"`). For one renderer only: `tf.BuiltinRenderer(grid=..., palette="none")` or
`palette=tf.Palette(...)`.

## Rich
```Python
print(table.render(tf.RichRenderer(box=rich.box.ROUNDED)))    # a string
console.print(tf.to_rich(table, title="People"))              # a rich.table.Table for your own Console
```
Headers, alignment, widths, truncation, formatters, row colours and nested tables carry over. Rich has no
equivalent of the built-in grid classes (use its `box`), the wrap indent prefix, front or middle truncation,
`sample`, or padding per column (the largest is used for all). `RichRenderer(width=N)` limits the width, as
does the table's `max_table_width`; with neither, the table is as wide as its content. A table from `to_rich()`
is as wide as your Console allows. `import tableformatter` never imports Rich.

## Upgrading from 0.1.x
The 0.1.x API is unchanged: `generate_table()`, `Column`, `(name, options)` tuples with `COL_OPT_*` keys, `Row`,
row taggers, `use_attribs`, and the `TableFormatter` class. Calls that pass `columns` draw what they drew
before. The 0.1.x example programs are kept in [examples/legacy_api](examples/legacy_api).

With **no columns given**, these inputs are now read differently, on purpose:

| Input | 0.1.x | 2.0 |
|---|---|---|
| list of dicts | keys shown as cell values, no header | keys as headers, values in cells |
| list of namedtuples | positions, no header | field names as headers |
| list of strings | one character per column | one value column |
| dict of strings | keys as columns, one character per row | key/value rows |
| dict of unequal-length lists | keys as columns, short ones padded | one row per key |

And a plain column name now selects the dict key or attribute of that name when any row has it (0.1.x treated
names as labels for positions). One 0.1.x rule is kept only in `generate_table()` and `TableFormatter`: there,
`attrib=` prefers an attribute of the row to a dict key of the same name, while `tf.ingest()` prefers the key.
The full list of differences is in [CHANGELOG.md](CHANGELOG.md).

## License
MIT. See [LICENSE](LICENSE).
