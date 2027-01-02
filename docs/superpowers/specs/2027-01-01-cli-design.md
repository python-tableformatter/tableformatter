# `tfmt` command-line tool: design

Status: draft for the owner's approval, 2027-01-01 (revised after a builder's read-through). Board card: TF-15.

## Intent

A console command, `tfmt`, that reads tabular or record data from standard input (or a file) and draws it as a
table with tableformatter. It serves three uses equally:

- peeking at a data file: `tfmt < data.csv`, `tfmt data.jsonl`
- watching a live stream: `tail -f app.jsonl | tfmt`
- tidying the output of other commands: `kubectl get pods | tfmt`

Why: it is a quick way to try the library and a convenience for people who already have it installed. It is
not meant to compete with Miller, csvkit or jq. What it offers that most table printers do not is what the
library already does: nested JSON drawn as tables in cells or flattened to columns, tables fitted to the
terminal with per-column wrapping, and drawing rows as they arrive.

## Goals

- `tfmt` with no flags does something sensible for JSONL, JSON, CSV, TSV and column-aligned text.
- The same command works on a finished file and on a live pipe, with no mode flag.
- Flags map onto options the library already has. No new runtime dependencies (standard library parsers).
- Also runnable as `python -m tableformatter`.

## Non-goals

- Filtering, sorting, computing or joining (use jq, Miller, DuckDB).
- Output formats other than the drawn table.
- The Rich renderer (can be added later as a flag).
- A public reader API in the library. The parsers are private to the CLI module for now.

## Anti-goals

- A live pipe that shows nothing until a flag is remembered.
- Silently dropping or mangling input: text values print as they were given and JSON values print as JSON
  would write them; a line that cannot be parsed is an error unless the user asked to skip such lines; data
  that could not be shown is reported on standard error.
- Importing the CLI, or argparse, when the library is imported.

## Approaches considered

- **A. One path: collect a first batch, then stream (chosen by the owner).** Read rows until there are enough
  to measure, or input ends, or input goes quiet; draw them; then draw later rows one at a time at the same
  widths. A file smaller than the batch looks exactly like a fully measured table; a live pipe draws promptly.
  Cost: on very long input, later rows are fitted to widths measured on the first batch.
- **B. Two modes: read everything by default, `--follow` to stream.** Perfect widths for files, but a live pipe
  shows nothing without the flag and a huge file is held in memory.
- **C. Always stream with a small sample.** Simplest and constant memory, but ordinary files get poorly fitted
  widths.

## Behaviour

### Input

`tfmt [FILE]`: reads FILE, or standard input when FILE is absent or `-`. Text is decoded as UTF-8; bytes that
are not valid UTF-8 are replaced, not fatal. A leading byte-order mark is dropped.

Formats (`-f/--format`, default `auto`):

| Name | Meaning |
|---|---|
| `jsonl` | one JSON value per line; blank lines ignored. An object is a record; an array is a row of values, in columns named `1`, `2`, ...; any other value is a row of one value |
| `json` | one whole JSON document (an array of records, an object of lists, ...). Read completely, then handed to `tfmt.ingest()`, so the library's guessing applies |
| `csv` | `csv` module, comma |
| `tsv` | `csv` module, tab |
| `columns` | aligned text; columns are cut at the blank gaps that run down the whole first batch (below) |
| `words` | each line split on runs of whitespace |

`-d/--delimiter CHAR` sets the delimiter and implies `csv` unless a format is given.

Automatic detection looks at the first non-blank line only, so a live stream is never held up:

1. starts with `{`: `jsonl` if that line alone is valid JSON; `json` if it is JSON that stops short at the end of
   the line; otherwise it is not JSON and the rules below apply (`[INFO] started` is text)
2. starts with `[`: as rule 1, and `json` too when the line is an array holding any object or array
   (a one-line document such as `[{"a": 1}, {"a": 2}]`); `jsonl` if it is an array of plain values (a row)
3. contains a tab: `tsv`
4. contains a comma or a semicolon, and no run of two or more spaces: `csv` with that delimiter (comma wins
   when both are present)
5. otherwise `columns`

`words` is never detected; it is chosen with `-f words`.

In `columns` and `words` input, a line made only of `-`, `=`, `+`, `|` and spaces (three or more) draws a rule
and is left out; in `columns` input, the first such line with more than one stroke defines the columns (one
under each stroke) in place of gap detection. A JSON document that is an object with one key holding an array of objects is drawn as that
array.

One more rule after reading: when detected (not forced) `jsonl` input turns out to be a single object and
nothing else, it is treated as a `json` document. So `curl .../thing.json | tfmt` showing
`{"name": "x", "tags": [...]}` gets the library's guess for a single object, not a one-row table.

In `csv`, `tsv`, `columns` and `words` input a trailing carriage return is dropped from each line.

Header: the first line of `csv`, `tsv`, `columns` and `words` input names the columns. `--no-header` treats it
as data and names the columns `1`, `2`, .... Within the first batch, a row with more values than there are
headers gets extra columns named by position; a short row has empty cells. A header with no rows after it is
drawn as a table with no rows.

`columns` format: tabs are expanded, then a gap is a character position that holds a space (or lies past the
end of the line) in the header and in most rows of the first batch: under a header, fewer than half the rows
may overrun a gap (long numbers in `ps aux`); with `--no-header` every row must agree. Each unbroken run of gap positions
separates two columns. This handles right-aligned columns (`ps`, `df`) and headers whose words are one space
apart (`PID TTY`), and it keeps `LAST SEEN` together as long as some value beneath it spans the space. A column
whose header is not blank but whose cells are all blank in the batch is joined to the column on its left
(`Mounted` + `on`). Rows after the first batch are cut at the same positions; if a cut would land inside a
word, the word goes to the column it started in: a value that began in the left column overran it (as in
`docker ps`), and one that began in the gap is a right-aligned value too long for its own column (as in `ps`).
This applies to the rows of the first batch too. The last column takes the rest of the line. With
`--no-header` the gaps come from the rows alone.

### The first batch, then streaming

Rows are read until the first of:

- the batch size is reached (`--sample N`, default 1000)
- input ends
- at least one row has arrived and no new line has arrived for 0.3 seconds

The batch is drawn with widths measured on all of it. If input has not ended, each later row is drawn as it
arrives, at those widths; the bottom border is drawn when input ends. `--all` reads all input before drawing.
`json` format, and `--transpose`, always read all input.

When the batch ended because input went quiet (a live stream), later values may be wider than anything seen
so far. To leave room, the spare width of the line (the width limit minus the table's measured width) is
shared equally among the columns: each column's minimum width becomes its measured width plus its share. A column never
grows past `--max-col-width`. This only applies when there is a width limit; with none (a live stream piped onward), later values wrap at the
measured widths, and `-w` is the remedy.

Columns are fixed by the first batch. When a later row has a field or an extra value with no column, the row
is drawn without it and, when input ends, one line on standard error says how many rows had undisplayed
fields and names them (up to ten). Naming the columns with `-c` avoids this for fields known in advance.

Reading must not block drawing: a quiet stream with rows pending shows them. This works the same on Linux,
macOS and Windows (a reader thread feeding a queue, not `select` on stdin).

Ctrl-C ends the table with its bottom border and exits with status 130. A closed output pipe (`tfmt | head`)
exits quietly with status 0.

### Output options

| Flag | Effect |
|---|---|
| `-c/--columns A,B,C` | show only these columns, in this order (names from the header or JSON keys; after `--flatten`, dotted names). With header-based formats, a name not in the header is a usage error that lists the names; with JSON, a name no record has gives an empty column |
| `-g/--grid NAME` | `fancy`, `alternating`, `sparse`, `inner`; default is the library's default grid. (`sparse` has no header row; `alternating` needs colour to differ from `fancy`) |
| `-w/--width N` | widest line allowed. Default: the terminal's width when output is a terminal, otherwise no limit. `-w 0` means no limit |
| `--max-col-width N` | no column wider than N |
| `--wrap MODE` | what to do with text wider than its column: `wrap` (default), `truncate`, `truncate-middle`, `truncate-front` |
| `--nested` | draw nested JSON objects, and arrays of objects, as tables inside cells, one level deep. Arrays of plain values stay JSON text. Reads all input before drawing, because a nested table cannot be fitted to widths chosen earlier |
| `--depth N` | as `--nested`, down to N levels. Values deeper than that are shown as compact JSON |
| `--flatten` | turn nested JSON objects into `parent.child` columns (done while reading, so it streams). Arrays are left as values |
| `--transpose` | one column per record, one row per field |
| `--no-header` | input has no header line |
| `--skip N` | ignore the first N lines of input (summary lines before the table) |
| `--hide-header` | do not draw the header row |
| `--color WHEN` | `auto` (default: colour only when output is a terminal), `always`, `never`. The CLI carries its own plain ANSI palette, so colour does not depend on `colorama` or `colored` being installed |
| `--skip-invalid` | ignore lines that cannot be parsed: JSONL lines that are not JSON, and anything the `csv` module rejects. Reported once, as a count, on standard error at the end |
| `--sample N`, `--all` | as above |
| `--version`, `-h/--help` | |

JSON values are shown as JSON writes them, at every depth: `true` and `false` (not `True`), numbers with the
digits they had in the input (`1e3` stays `1e3`), and `null` as an empty cell. Nested values with neither
`--nested` nor `--flatten` are shown as compact JSON text. The reader does this conversion before handing rows
to the library.

Numbers: a column whose values in the first batch all look like numbers (JSON numbers, or text such as `42`,
`-1.5`, `1e3`, `1,234`; empty cells ignored) is right-aligned. Values are never converted or reformatted.

With `json` format, `--flatten`, `-c` and right-alignment apply when the document is an array of objects; for
any other shape the library's guess is drawn as it stands; `-c` selects the fields of an object, and is passed
as column names for other shapes. Several documents one after another (as `jq .` prints) are read as an array
of them.

Output is written as UTF-8 where the stream allows; a character the output encoding cannot represent is
replaced, never an exception.

### Errors

Messages go to standard error as `tfmt: <message>`; exit status 2 for bad usage or unreadable input, 1 for
input that cannot be parsed. A parse error names the line number. Empty input prints nothing and exits 0.
Rows read before a bad line are drawn, inside the first batch or after it; the table is closed with its bottom
border before the error message.

## Constraints

- Python 3.10+, no new runtime dependencies.
- Lives in `tableformatter/cli.py` (with `tableformatter/__main__.py` and a `[project.scripts]` entry
  `tfmt = "tableformatter.cli:run"` (`run` calls `main` and leaves the process at once, because the reader
  thread may still be waiting on standard input)). Not imported by `tableformatter/__init__.py`.
- `main(argv=None, stdin=None, stdout=None, stderr=None) -> int` so tests can drive it without a subprocess.
  `stdin` is a binary stream (default `sys.stdin.buffer`); a text stream is accepted too. `stdout` and `stderr`
  are text streams.
- The CLI may use the package's private layout code for measured widths.
- One library fix comes with it, test-first: truncation (`--wrap truncate...`) must cut by display width, so
  wide characters do not overflow a column. Very narrow columns with `truncate-middle` keep their documented
  limits.
- Developed test-first on branch `cli`, cut from `v2`. Whether it ships in 2.0 or 2.1 is the owner's call at
  merge time.

## My calls (not yet confirmed by the owner)

- Automatic format detection with `--format` to override; the detection rules above.
- `columns` parsing from blank gaps down the first batch; `words` as an explicit alternative.
- An unparseable line is an error by default, even on a live stream; `--skip-invalid` relaxes it.
- Fields first seen after the first batch are not drawn, and are reported on standard error at the end.
- JSON values shown in JSON's spelling; `null` as an empty cell.
- Right-aligning numeric-looking columns without converting values.
- `--flatten` done in the reader; nested values shown as compact JSON by default.
- Batch size 1000 and a 0.3 second quiet period.
- Sharing spare line width among columns for live streams.
- No Rich flag and no public reader API in this version.
- A positional FILE argument beside standard input.

## Known limits (accepted)

- A banner or other stray first line changes what is detected; `-f` is the answer.
- Escape sequences and control characters inside values are passed through as they are.
- Headerless aligned text: when the first line gives one column but the lines below it agree on several
  (`ls -l` under its `total` line), the first line is treated as data and the columns are named by position.
  Other headerless text needs `--no-header`.

## Left to the builder

- How the reader thread, queue and quiet-period timing are structured, provided the behaviour above holds and
  tests do not depend on real sleeps more than necessary.
- README section and changelog wording; an example under `examples/`.
