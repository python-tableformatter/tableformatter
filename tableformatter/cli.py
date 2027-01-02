"""The tfmt command: read JSONL, JSON, CSV, TSV or aligned text and draw it as a table.

    tfmt data.csv
    tail -f app.jsonl | tfmt
    kubectl get pods | tfmt

Input is read on a thread. The first batch of lines (a sample's worth, or all there is when input ends or goes
quiet) decides the columns and their widths; rows that arrive later are drawn one at a time at those widths.

This module is not imported by the package: it is reached through the `tfmt` command or `python -m
tableformatter`.
"""
from __future__ import annotations

import argparse
import csv
import itertools
import json
import os
import queue
import re
import shutil
import sys
import threading
from collections.abc import Iterator
from typing import Any, NoReturn

import tableformatter as tfmt

from .render.builtin.text import display_width

QUIET = 0.3  # seconds without a new line before a live stream's first rows are drawn
SAMPLE = 1000
HEADED = ("csv", "tsv", "columns", "words")  # formats whose first line names the columns
GRIDS = {"fancy": tfmt.FancyGrid, "alternating": tfmt.AlternatingRowGrid, "sparse": tfmt.SparseGrid,
         "inner": tfmt.InnerGrid}
WRAPS = {"wrap": tfmt.WrapMode.WRAP, "truncate": tfmt.WrapMode.TRUNCATE_END,
         "truncate-middle": tfmt.WrapMode.TRUNCATE_MIDDLE, "truncate-front": tfmt.WrapMode.TRUNCATE_FRONT}
COLORS = tfmt.Palette(text_white="\x1b[37m", text_yellow="\x1b[93m", text_red="\x1b[91m", text_green="\x1b[92m",
                      text_blue="\x1b[94m", bg_row="\x1b[100m", bg_reset="\x1b[49m", bold="\x1b[1m",
                      reset="\x1b[22;39;49m")
NUMBER = re.compile(r"[-+]?(\d[\d,]*(\.\d*)?|\.\d+)([eE][-+]?\d+)?%?")

_END = object()


class _Problem(Exception):
    """Something to tell the user on standard error; `status` is the exit status."""

    def __init__(self, message: str, status: int = 1) -> None:
        super().__init__(message)
        self.status = status


class _OutputClosed(Exception):
    """Whatever read our output has gone away (`tfmt | head`)."""


class _Json(str):
    """A JSON number, true, false or null kept as its text (null is ''), so it prints as JSON spelt it."""

    __slots__ = ()


# ---------------------------------------------------------------------------------------------------- reading

class _Lines:
    """The input's lines, read on a thread so that a stream that has gone quiet can be noticed."""

    def __init__(self, stream: Any) -> None:
        self._queue: queue.Queue[Any] = queue.Queue(maxsize=10_000)
        self._first = True
        self.ended = False
        threading.Thread(target=self._read, args=(stream,), daemon=True).start()

    def _read(self, stream: Any) -> None:
        try:
            while line := stream.readline():
                self._queue.put(line)
        except BaseException as error:  # handed to the main thread, which is the one that can report it
            self._queue.put(error)
        self._queue.put(_END)

    def get(self, timeout: float | None = None) -> Any:
        """The next line; _END when input is over; None when `timeout` seconds pass without one."""
        waited = 0.0
        while not self.ended:
            step = 0.5 if timeout is None else min(0.5, timeout - waited)  # short waits keep Ctrl-C responsive
            try:
                item = self._queue.get(timeout=max(step, 0.001))
            except queue.Empty:
                waited += step
                if timeout is not None and waited >= timeout:
                    return None
                continue
            if item is _END:
                self.ended = True
            elif isinstance(item, BaseException):
                self.ended = True
                raise item
            else:
                return self._text(item)
        return _END

    def _text(self, line: bytes | str) -> str:
        text = line.decode("utf-8", "replace") if isinstance(line, bytes) else line
        if self._first:
            self._first = False
            text = text.removeprefix("\ufeff")
        return text


class _Feed:
    """The first batch of lines and then the live ones, as one iterator that knows where it is."""

    def __init__(self, batch: list[str], lines: _Lines) -> None:
        self._batch, self._lines = batch, lines
        self._next = 0
        self.number = 0  # of the line handed out last, counting from 1
        self.interrupted = False

    @property
    def in_batch(self) -> bool:
        return self._next < len(self._batch)

    def __iter__(self) -> _Feed:
        return self

    def __next__(self) -> str:
        if self.in_batch:
            line = self._batch[self._next]
            self._next += 1
        else:
            try:
                line = self._lines.get()
            except KeyboardInterrupt:
                self.interrupted = True
                raise StopIteration from None
            if line is _END:
                raise StopIteration
        self.number += 1
        return line


def detect(line: str) -> tuple[str, str]:
    """(format, delimiter) guessed from the first line that is not blank."""
    text = line.strip()
    if text[:1] in ("{", "["):
        try:
            value = json.loads(text)
        except ValueError:
            return "json", ""
        if isinstance(value, list) and any(isinstance(item, (dict, list)) for item in value):
            return "json", ""  # a whole document on one line
        return "jsonl", ""
    if "\t" in text:
        return "tsv", "\t"
    if not re.search(r" {2,}", text):
        for delimiter in ",;":
            if delimiter in text:
                return "csv", delimiter
    return "columns", ""


def _first_lines(lines: _Lines, args: argparse.Namespace, quiet: float) -> list[str]:
    """Read the first batch, and settle args.format (and args.delimiter) from its first line."""
    batch: list[str] = []
    filled = 0  # lines that are not blank
    while True:
        needed = 2 if args.format in HEADED and not args.no_header else 1  # a header alone is not worth drawing
        wait = None if args.all or args.format in (None, "json") or filled < needed else quiet
        line = lines.get(wait)
        if line is None or line is _END:
            return batch
        batch.append(line)
        if line.strip():
            filled += 1
            if args.format is None:
                args.format, delimiter = detect(line)
                args.detected = True
                args.delimiter = args.delimiter or delimiter
            if filled >= args.sample + needed - 1 and args.format != "json" and not args.all:
                return batch


# ---------------------------------------------------------------------------------------------------- parsing
# Each parser yields one record per step: a dict (named values), a list (values by position) or None (a line
# that held no record). Yielding for every line is what lets the caller stop at the end of the first batch.

def _parse_json(text: str) -> Any:
    return _spelt(json.loads(text, parse_float=_Json, parse_int=_Json, parse_constant=_Json))


def _spelt(value: Any) -> Any:
    """true, false and null as JSON spells them, all the way down."""
    if value is None:
        return _Json("")
    if isinstance(value, bool):
        return _Json("true" if value else "false")
    if isinstance(value, dict):
        return {key: _spelt(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_spelt(item) for item in value]
    return value


def _compact(value: Any) -> str:
    """One line of JSON for a value that _parse_json read."""
    if isinstance(value, _Json):
        return value or "null"
    if isinstance(value, dict):
        return "{" + ", ".join(f"{json.dumps(key, ensure_ascii=False)}: {_compact(item)}"
                               for key, item in value.items()) + "}"
    if isinstance(value, list):
        return "[" + ", ".join(_compact(item) for item in value) + "]"
    return json.dumps(value, ensure_ascii=False)


def _cell(value: Any, depth: int) -> Any:
    """What goes in a cell: nested values stay nested down to `depth`, and are JSON text below that."""
    if isinstance(value, dict):
        return {key: _cell(item, depth - 1) for key, item in value.items()} if depth > 0 else _compact(value)
    if isinstance(value, list):
        return [_cell(item, depth - 1) for item in value] if depth > 0 else _compact(value)
    return value


def _flat(record: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    flat: dict[str, Any] = {}
    for key, value in record.items():
        if isinstance(value, dict) and value:
            flat.update(_flat(value, f"{prefix}{key}."))
        else:
            flat[prefix + key] = value
    return flat


def _jsonl(feed: _Feed, args: argparse.Namespace, state: _State) -> Iterator[Any]:
    for line in feed:
        if not line.strip():
            yield None
            continue
        try:
            value = _parse_json(line)
        except ValueError as error:
            if not args.skip_invalid:
                raise _Problem(f"line {feed.number}: not JSON ({error}). --skip-invalid ignores such lines") from None
            state.skipped += 1
            yield None
            continue
        if isinstance(value, dict):
            yield _flat(value) if args.flatten else value
        elif isinstance(value, list):
            yield {str(position): item for position, item in enumerate(value, 1)}
        else:
            yield {"value": value}


def _delimited(feed: _Feed, args: argparse.Namespace, state: _State) -> Iterator[Any]:
    reader = csv.reader(feed, delimiter=args.delimiter or ("\t" if args.format == "tsv" else ","))
    while True:
        try:
            row = next(reader)
        except StopIteration:
            return
        except csv.Error as error:
            if not args.skip_invalid:
                raise _Problem(f"line {feed.number}: {error}. --skip-invalid ignores such lines") from None
            state.skipped += 1
            row = []
        yield row or None


def _words(feed: _Feed, args: argparse.Namespace, state: _State) -> Iterator[Any]:
    for line in feed:
        yield line.split() or None


def _aligned(feed: _Feed, args: argparse.Namespace, state: _State, batch: list[str]) -> Iterator[Any]:
    starts = _column_starts([_plain(line) for line in batch if line.strip()], header=not args.no_header)
    for line in feed:
        text = _plain(line)
        yield _cut(text, starts) if text else None


def _plain(line: str) -> str:
    return line.rstrip("\r\n").expandtabs().rstrip()


def _column_starts(lines: list[str], header: bool) -> list[int]:
    """Where each column of aligned text begins: after every gap that is blank in all of these lines."""
    width = max(map(len, lines), default=0)
    blank = [all(position >= len(line) or line[position] == " " for line in lines) for position in range(width)]
    starts = [position for position in range(width) if not blank[position] and (position == 0 or blank[position - 1])]
    if header and len(lines) > 1:
        # A word with nothing beneath it ("on" of "Mounted on") or values with no word above them (the second
        # word of a command) do not make a column: they belong to the column on their left.
        pieces = [_cut(line, starts) for line in lines]
        for index in range(len(starts) - 1, 0, -1):
            if not pieces[0][index] or not any(row[index] for row in pieces[1:]):
                del starts[index]
    return starts


def _cut(line: str, starts: list[int]) -> list[str]:
    pieces, begin = [], 0
    for start in starts[1:]:
        cut = max(start, begin)
        if 0 < cut < len(line) and line[cut - 1] != " ":  # a value overran its column: cut after that word
            space = line.find(" ", cut)
            cut = len(line) if space < 0 else space
        pieces.append(line[begin:cut].strip())
        begin = cut
    pieces.append(line[begin:].strip())
    return pieces


# ---------------------------------------------------------------------------------------------------- drawing

class _State:
    """What is counted along the way, for the notes written when input ends."""

    def __init__(self) -> None:
        self.skipped = 0  # lines that could not be read (--skip-invalid)
        self.unshown_rows = 0
        self.unshown: dict[str, None] = {}  # names of fields that have no column, in the order met
        self.problem: _Problem | None = None


class _Output:
    def __init__(self, stream: Any) -> None:
        self._stream = stream

    def write(self, text: str) -> None:
        try:
            try:
                self._stream.write(text)
            except UnicodeEncodeError:
                encoding = getattr(self._stream, "encoding", None) or "ascii"
                self._stream.write(text.encode(encoding, "replace").decode(encoding))
            self._stream.flush()
        except (BrokenPipeError, ValueError) as error:  # ValueError: the stream was closed
            raise _OutputClosed from error


def _is_number(value: Any) -> bool:
    return isinstance(value, str) and NUMBER.fullmatch(value.strip()) is not None


def _names(records: list[Any], header: list[str] | None) -> list[str]:
    """The column names for these records: the header (extended for longer rows), or the union of keys."""
    if header is None:
        return list(dict.fromkeys(key for record in records for key in record))
    longest = max([len(header), *(len(record) for record in records)])
    return header + [str(position) for position in range(len(header) + 1, longest + 1)]


class _Rows:
    """Turns records into rows of cells under a fixed list of column names."""

    def __init__(self, names: list[str], shown: list[str], depth: int, state: _State, report: bool) -> None:
        self._names, self._shown, self._depth, self._state, self._report = names, shown, depth, state, report
        self._positions = [names.index(name) if name in names else None for name in shown]

    def row(self, record: Any, late: bool = False) -> list[Any]:
        if isinstance(record, dict):
            values = [record.get(name, "") for name in self._shown]
            extra = [key for key in record if key not in self._names and record[key] != ""] if late else []
        else:
            values = [record[at] if at is not None and at < len(record) else "" for at in self._positions]
            extra = [str(position) for position in range(len(self._names) + 1, len(record) + 1)] if late else []
        if extra and self._report:
            self._state.unshown_rows += 1
            self._state.unshown.update(dict.fromkeys(extra))
        return [_cell(value, self._depth) for value in values]


def _measured(text: Any) -> int | None:
    return max(map(display_width, str(text).split("\n"))) if isinstance(text, str) else None


def _columns(shown: list[str], rows: list[list[Any]], spare: int) -> list[tfmt.Column]:
    """Columns for these names; numeric-looking ones right-aligned; `spare` characters shared out as room."""
    columns = []
    for index, name in enumerate(shown):
        values = [row[index] for row in rows if row[index] != ""]
        right = tfmt.ColumnAlignment.AlignRight if values and all(map(_is_number, values)) else None
        widths = [_measured(value) for value in [name, *values]]
        room = max(widths) + spare // len(shown) if spare > 0 and None not in widths else None  # type: ignore[type-var]
        columns.append(tfmt.Column(name, cell_halign=right, header_halign=right, min_width=room))
    return columns


def _draw(args: argparse.Namespace, lines: _Lines, batch: list[str], out: _Output, state: _State) -> int:
    feed = _Feed(batch, lines)
    if args.format == "columns":
        records = _aligned(feed, args, state, batch)
    else:
        records = {"jsonl": _jsonl, "words": _words}.get(args.format, _delimited)(feed, args, state)

    def safely() -> Iterator[Any]:
        """The records that are not None; a problem or an interrupt ends them early and is kept for later."""
        try:
            yield from (record for record in records if record is not None)
        except _Problem as problem:
            state.problem = problem

    first: list[Any] = []
    stream = safely()
    while feed.in_batch and (record := next(stream, _END)) is not _END:
        first.append(record)

    header = None
    if args.format in HEADED:
        header = [] if args.no_header or not first else [str(name) for name in first.pop(0)]
    elif args.detected and lines.ended and len(first) == 1 and isinstance(first[0], dict) and not state.problem:
        return _draw_document(args, first[0], out)  # one object and nothing else: a document, not a one-row table
    names = _names(first, header)
    if args.flatten and header is None:
        # An object that is null in some records would leave an empty column beside its parent.child columns.
        names = [name for name in names if not (any(other.startswith(name + ".") for other in names)
                                                and all(record.get(name, "") == "" for record in first))]
    shown = args.columns or names
    if header is not None and not args.no_header and (unknown := [name for name in shown if name not in names]):
        raise _Problem(f"no column named {', '.join(unknown)}: the columns are {', '.join(names)}", status=2)
    if not shown:
        return 0

    maker = _Rows(names, shown, args.depth, state, report=not args.columns)
    rows = [maker.row(record) for record in first]
    live = not lines.ended and not state.problem
    spare = 0
    if live and args.width:
        spare = args.width - display_width(_table(args, rows, _columns(shown, rows, 0)).render(_renderer(args)).split("\n")[0])
    columns = _columns(shown, rows, spare)

    if args.transpose:
        rows.extend(maker.row(record) for record in stream)
        plain = [tfmt.Column(name) for name in shown]  # a field's row mixes kinds of value: no right-alignment
        out.write(_table(args, rows, plain).transpose().render(_renderer(args)))
    else:
        later = (maker.row(record, late=True) for record in stream)
        for chunk in tfmt.stream(itertools.chain(rows, later), columns, sample=max(len(rows), 1), grid_style=args.grid,
                                 palette=args.palette, width=args.width, style=args.style, nesting_depth=args.depth,
                                 show_header=not args.hide_header):
            out.write(chunk)
    if state.problem:
        raise state.problem
    return 130 if feed.interrupted else 0


def _table(args: argparse.Namespace, data: Any, columns: Any) -> tfmt.Table:
    table = tfmt.ingest(data, columns=columns)
    table.style = args.style
    table.nesting_depth = args.depth
    if args.hide_header:
        table.show_header = False
    return table


def _renderer(args: argparse.Namespace) -> tfmt.BuiltinRenderer:
    return tfmt.BuiltinRenderer(grid=args.grid, palette=args.palette, width=args.width)


def _draw_document(args: argparse.Namespace, document: Any, out: _Output) -> int:
    """Draw a whole JSON document of any shape with the library's own guess."""
    table = _table(args, _cell(document, 2 + args.depth), args.columns or None)
    if not args.depth:
        table.formatters = {dict: _compact, list: _compact}
    drawn = (table.transpose() if args.transpose else table).render(_renderer(args))
    out.write(drawn)
    return 0


def _read_document(args: argparse.Namespace, lines: _Lines, batch: list[str]) -> Any:
    rest = iter(lines.get, _END)
    try:
        return _parse_json("".join(itertools.chain(batch, rest)))
    except ValueError as error:
        raise _Problem(f"not a JSON document ({error}). -f names another format") from None


# ---------------------------------------------------------------------------------------------------- the command

def _positive(text: str) -> int:
    number = int(text)
    if number < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return number


def _not_negative(text: str) -> int:
    number = int(text)
    if number < 0:
        raise argparse.ArgumentTypeError("must be 0 or more")
    return number


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tfmt", description="Draw JSONL, JSON, CSV, TSV or aligned text as a table.",
        epilog="examples:  tfmt data.csv  |  tail -f app.jsonl | tfmt --flatten  |  kubectl get pods | tfmt -g fancy")
    parser.add_argument("file", nargs="?", default="-", metavar="FILE", help="file to read; standard input when absent or -")
    parser.add_argument("--version", action="version", version=f"tfmt (tableformatter) {tfmt.__version__}")

    reading = parser.add_argument_group("input")
    reading.add_argument("-f", "--format", choices=["auto", "jsonl", "json", "csv", "tsv", "columns", "words"],
                         default="auto", help="input format; guessed from the first line by default. columns is "
                         "aligned text cut at its blank gaps, words splits each line on spaces")
    reading.add_argument("-d", "--delimiter", metavar="CHAR", help="field delimiter (implies csv)")
    reading.add_argument("--no-header", action="store_true", help="the first line is data, not column names")
    reading.add_argument("--flatten", action="store_true", help="nested JSON objects become parent.child columns")
    reading.add_argument("--skip-invalid", action="store_true", help="ignore lines that cannot be read")
    reading.add_argument("--sample", type=_positive, default=SAMPLE, metavar="N",
                         help=f"rows read before drawing, to choose columns and widths (default {SAMPLE}); "
                         "a stream that goes quiet is drawn sooner")
    reading.add_argument("--all", action="store_true", help="read all input before drawing")

    drawing = parser.add_argument_group("output")
    drawing.add_argument("-c", "--columns", metavar="A,B,C", help="show only these columns, in this order")
    drawing.add_argument("-g", "--grid", choices=list(GRIDS), help="grid style (sparse has no header row)")
    drawing.add_argument("-w", "--width", type=_not_negative, metavar="N",
                         help="widest line allowed; default is the terminal's width when writing to one; 0 for no limit")
    drawing.add_argument("--max-col-width", type=_positive, metavar="N", help="no column wider than N")
    drawing.add_argument("--wrap", choices=list(WRAPS), default="wrap", help="what to do with text wider than its column")
    drawing.add_argument("--nested", action="store_true", help="draw nested JSON values as tables inside cells")
    drawing.add_argument("--depth", type=_positive, metavar="N", help="as --nested, down to N levels")
    drawing.add_argument("--transpose", action="store_true", help="one column per record, one row per field")
    drawing.add_argument("--hide-header", action="store_true", help="do not draw the header row")
    drawing.add_argument("--color", choices=["auto", "always", "never"], default="auto",
                         help="colour: auto uses it only when writing to a terminal")
    return parser


def _settle(args: argparse.Namespace, stdout: Any) -> None:
    """Turn the options as typed into the values the rest of the module uses."""
    terminal = getattr(stdout, "isatty", lambda: False)()
    args.detected = False
    args.format = None if args.format == "auto" else args.format
    if args.delimiter and args.format is None:
        args.format = "csv"
    args.columns = [name.strip() for name in args.columns.split(",") if name.strip()] if args.columns else []
    args.grid = GRIDS[args.grid]() if args.grid else None
    if args.width is None and terminal:
        args.width = shutil.get_terminal_size().columns
    args.width = args.width or None
    args.depth = args.depth or (1 if args.nested else 0)
    args.style = tfmt.Style(max_width=args.max_col_width, wrap_mode=WRAPS[args.wrap])
    args.palette = COLORS if args.color == "always" or (args.color == "auto" and terminal) else tfmt.Palette()
    args.all = args.all or args.transpose


def main(argv: list[str] | None = None, stdin: Any = None, stdout: Any = None, stderr: Any = None, *,
         quiet: float = QUIET) -> int:
    """Run tfmt; returns the exit status. `stdin` is a binary (or text) stream; `quiet` is in seconds."""
    args = _parser().parse_args(argv)
    stdout = sys.stdout if stdout is None else stdout
    stderr = sys.stderr if stderr is None else stderr
    _settle(args, stdout)
    out, state = _Output(stdout), _State()

    def note(message: str) -> None:
        stderr.write(f"tfmt: {message}\n")

    opened = None
    try:
        if args.file != "-":
            try:
                stdin = opened = open(args.file, "rb")  # closed in the finally below
            except OSError as error:
                raise _Problem(f"cannot read {args.file}: {error.strerror}", status=2) from None
        elif stdin is None:
            stdin = sys.stdin.buffer
        lines = _Lines(stdin)
        batch = _first_lines(lines, args, quiet)
        if args.format is None:  # nothing but blank lines
            status = 0
        elif args.format == "json":
            document = _read_document(args, lines, batch)
            rows = document if isinstance(document, list) and document and all(isinstance(i, dict) for i in document) else None
            if rows is None:
                status = _draw_document(args, document, out)
            else:
                args.format, args.detected = "jsonl", False
                status = _draw(args, _Ended(), [_compact(row) + "\n" for row in rows], out, state)
        else:
            status = _draw(args, lines, batch, out, state)
    except _Problem as problem:
        note(str(problem))
        status = problem.status
    except _OutputClosed:
        return 0
    except KeyboardInterrupt:
        return 130
    finally:
        if opened:
            opened.close()
    if state.skipped:
        note(f"skipped {state.skipped} line{'s' if state.skipped != 1 else ''} that could not be read")
    if state.unshown:
        names = list(state.unshown)
        listed = ", ".join(names[:10]) + (", ..." if len(names) > 10 else "")
        note(f"{state.unshown_rows} row{'s' if state.unshown_rows != 1 else ''} had fields that are not shown: "
             f"{listed} (name columns with -c, or raise --sample)")
    return status


class _Ended:
    """Stands in for _Lines when every line is already in hand."""

    ended = True

    def get(self, timeout: float | None = None) -> Any:
        return _END


def run() -> NoReturn:
    """The `tfmt` console command."""
    status = main()
    try:
        sys.stdout.flush()
    except BrokenPipeError:
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())  # or Python reports it again at exit
    sys.exit(status)
