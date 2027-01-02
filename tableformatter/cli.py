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
from collections.abc import Callable, Iterator
from typing import Any, NoReturn

from wcwidth import wcwidth

import tableformatter as tfmt

from .render.builtin.text import display_width

QUIET = 0.3  # seconds without a new line before a live stream's first rows are drawn
SAMPLE = 1000
HEADED = ("csv", "tsv", "columns", "words")  # formats whose first line names the columns
GRIDS: dict[str, Callable[[], tfmt.Grid]] = {
    "fancy": tfmt.FancyGrid, "alternating": tfmt.AlternatingRowGrid, "sparse": tfmt.SparseGrid, "inner": tfmt.InnerGrid}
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

    def __init__(self, batch: list[str], lines: _Lines | _Ended, state: _State) -> None:
        self._batch, self._lines, self._state = batch, lines, state
        self._next = 0
        self.number = 0  # of the line handed out last, counting from 1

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
                self._state.interrupted = True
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
        except json.JSONDecodeError as error:
            if error.pos >= len(text):
                return "json", ""  # JSON that stops short: a document that goes on over more lines
            value = _END  # not JSON at all ("[INFO] started"): some kind of text
        if value is not _END:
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


def _first_lines(lines: _Lines, args: argparse.Namespace, quiet: float, state: _State) -> list[str]:
    """Read the first batch, and settle args.format (and args.delimiter) from its first line."""
    batch: list[str] = []
    filled = 0  # lines that are not blank
    while True:
        needed = 2 if args.format in HEADED and not args.no_header else 1  # a header alone is not worth drawing
        wait = None if args.all or args.format in (None, "json") or filled < needed else quiet
        try:
            line = lines.get(wait)
        except KeyboardInterrupt:
            lines.ended = state.interrupted = True  # draw what has arrived, then stop
            return batch
        if line is None or line is _END:
            state.went_quiet = line is None
            return batch
        batch.append(line)
        if line.strip():
            filled += 1
            if args.format is None:
                args.format, delimiter = detect(line)
                args.detected = True
                args.delimiter = args.delimiter or delimiter
            needed = 2 if args.format in HEADED and not args.no_header else 1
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
        if depth > 0 and value and all(isinstance(item, dict) for item in value):  # records: one table
            return [{key: _cell(item, depth - 1) for key, item in record.items()} for record in value]
        return _compact(value)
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
    csv.field_size_limit(2**31 - 1)  # the default refuses fields over 131072 characters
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
        yield None if _is_rule(line) else line.split() or None


def _aligned(feed: _Feed, args: argparse.Namespace, state: _State, batch: list[str]) -> Iterator[Any]:
    lines = [_plain(line) for line in batch if line.strip() and not _is_rule(line)]
    ruled = next((_ruled(line) for line in batch if _is_rule(line) and len(line.split()) > 1), None)
    starts = ruled or _column_starts(lines, header=not args.no_header)
    if not args.no_header and len(starts) == 1 and len(lines) > 2:
        # One column under the first line, yet the lines below it agree on several (`ls -l` under its "total"
        # line): the first line is not a header. Treat it as data and name the columns by position.
        below = _column_starts(lines[1:], header=False)
        if len(below) > 1:
            starts, args.no_header = below, True
    for line in feed:
        text = _plain(line)
        yield _cut(text, starts) if text and not _is_rule(line) else None


def _ruled(line: str) -> list[tuple[int, int]]:
    """The columns a rule such as `-----  ---- ------` marks out: one under each of its strokes."""
    text = line.rstrip("\r\n").expandtabs()
    return [(match.start(), match.end()) for match in re.finditer(r"\S+", text)]


def _is_rule(line: str) -> bool:
    """A line that only draws a rule under a header or between rows, such as `-----  ----` or `+++-====`."""
    text = line.strip()
    return len(text) >= 3 and not text.strip("-=+| ")


def _plain(line: str) -> list[str]:
    """The line as one string per display column, so that positions line up as they do on screen: a wide
    character is followed by an empty string, and a combining character joins the one before it."""
    text = line.rstrip("\r\n").expandtabs().rstrip()
    if text.isascii():
        return list(text)
    cells: list[str] = []
    for char in text:
        width = wcwidth(char)
        if width <= 0 and cells:
            cells[-1 if cells[-1] else -2] += char
        else:
            cells.extend([char, ""] if width == 2 else [char])
    return cells


def _column_starts(lines: list[list[str]], header: bool) -> list[tuple[int, int]]:
    """Where each column of aligned text begins and ends: the columns lie between the gaps that are blank in the
    header and in most other lines. Under a header, a minority of lines may overrun a gap, as long numbers do
    in `ps aux`; _cut gives each such value to the column it belongs to. Without a header every line must agree."""
    def blank(line: list[str], position: int) -> bool:
        return position >= len(line) or line[position] == " "

    head, rows = (lines[0], lines[1:]) if header and lines else (None, lines)
    width = max(map(len, lines), default=0)
    allowed = max(len(rows) - 1, 0) // 2 if head is not None else 0
    gap = [(head is None or blank(head, position)) and sum(not blank(row, position) for row in rows) <= allowed
           for position in range(width)]
    spans = []
    for position in range(width):
        if not gap[position] and (position == 0 or gap[position - 1]):
            spans.append((position, position + 1))
        elif not gap[position]:
            spans[-1] = (spans[-1][0], position + 1)
    if head is not None and rows:
        # A word with nothing beneath it ("on" of "Mounted on") or values with no word above them (the second
        # word of a command) do not make a column: they belong to the column on their left.
        pieces = [_cut(line, spans) for line in lines]
        for index in range(len(spans) - 1, 0, -1):
            if not pieces[0][index] or not any(row[index] for row in pieces[1:]):
                spans[index - 1:index + 1] = [(spans[index - 1][0], spans[index][1])]
                pieces = [_cut(line, spans) for line in lines]
    return spans


def _cut(line: list[str], spans: list[tuple[int, int]]) -> list[str]:
    pieces, begin = [], 0
    for (_, left_end), (start, _) in itertools.pairwise(spans):
        cut = max(start, begin)
        if 0 < cut < len(line) and line[cut - 1] != " " and line[cut] != " ":
            # A value runs across the boundary. One that began in the left column overran it to the right; one
            # that began in the gap is a right-aligned value too long for its own column.
            word_start = next((at + 1 for at in range(cut - 1, -1, -1) if line[at] == " "), 0)
            word_end = line.index(" ", cut) if " " in line[cut:] else len(line)
            cut = word_end if word_start < left_end else max(word_start, begin)
        pieces.append("".join(line[begin:cut]).strip())
        begin = cut
    pieces.append("".join(line[begin:]).strip())
    return pieces


# ---------------------------------------------------------------------------------------------------- drawing

class _State:
    """What is counted along the way, for the notes written when input ends."""

    def __init__(self) -> None:
        self.skipped = 0  # lines that could not be read (--skip-invalid)
        self.unshown_rows = 0
        self.unshown: dict[str, None] = {}  # names of fields that have no column, in the order met
        self.problem: _Problem | None = None
        self.interrupted = False
        self.went_quiet = False  # the first batch ended because a live stream paused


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

    def __init__(self, names: list[str], shown: list[str], depth: int, state: _State, chosen: bool) -> None:
        self._names, self._shown, self._depth, self._state, self._report = names, shown, depth, state, not chosen
        # Positions, for records that are lists. Names may repeat in a header, so only a chosen name is looked up.
        self._positions = [names.index(name) if name in names else None for name in shown] if chosen else [*range(len(shown))]

    def row(self, record: Any, late: bool = False) -> list[Any]:
        if isinstance(record, dict):
            values = [record.get(name, "") for name in self._shown]
            extra = [key for key in record if key not in self._names and record[key] != ""] if late else []
        else:
            values = [record[at] if at is not None and at < len(record) else "" for at in self._positions]
            extra = [str(position) for position in range(len(self._names) + 1, len(record) + 1)
                     if record[position - 1] != ""] if late else []
        if extra and self._report:
            self._state.unshown_rows += 1
            self._state.unshown.update(dict.fromkeys(extra))
        return [_cell(value, self._depth) for value in values]


def _measured(text: Any) -> int | None:
    return max(map(display_width, str(text).split("\n"))) if isinstance(text, str) else None


def _columns(shown: list[str], rows: list[list[Any]], spare: int, limit: int | None = None) -> list[tfmt.Column]:
    """Columns for these names; numeric-looking ones right-aligned; `spare` characters shared out as room."""
    columns = []
    for index, name in enumerate(shown):
        values = [row[index] for row in rows if row[index] != ""]
        right = tfmt.ColumnAlignment.AlignRight if values and all(map(_is_number, values)) else None
        widths = [_measured(value) for value in [name, *values]]
        known = [width for width in widths if width is not None]
        room = max(known) + spare // len(shown) if spare > 0 and len(known) == len(widths) else None
        if room and limit:
            room = min(room, limit)
        columns.append(tfmt.Column(name, cell_halign=right, header_halign=right, min_width=room,
                                   formatter=tfmt.AlignDecimal() if right else None))
    return columns


def _draw(args: argparse.Namespace, lines: _Lines | _Ended, batch: list[str], out: _Output, state: _State) -> int:
    feed = _Feed(batch, lines, state)
    feed.number = args.skip if isinstance(lines, _Lines) else 0
    if args.format == "columns":
        records = _aligned(feed, args, state, batch)
    else:
        records = {"jsonl": _jsonl, "words": _words}.get(args.format, _delimited)(feed, args, state)

    def safely() -> Iterator[Any]:
        """The records (None for a line without one); a problem ends them early and is kept for later."""
        try:
            yield from records
        except _Problem as problem:
            state.problem = problem

    first: list[Any] = []
    every = safely()
    while feed.in_batch and (record := next(every, _END)) is not _END:
        if record is not None:
            first.append(record)
    stream = (record for record in every if record is not None)

    header = None
    if args.format in HEADED:
        header = [] if args.no_header or not first else [str(name) for name in first.pop(0)]
    elif (args.detected and lines.ended and len(first) == 1 and isinstance(first[0], dict)
          and not state.problem and not state.interrupted):
        return _draw_whole(args, first[0], out, state)  # one object and nothing else: a document, not a row
    names = _names(first, header)
    if args.flatten and header is None:
        # An object that is null in some records would leave an empty column beside its parent.child columns.
        names = [name for name in names if not (any(other.startswith(name + ".") for other in names)
                                                and all(record.get(name, "") == "" for record in first))]
    shown = args.columns or names
    if header is not None and (unknown := [name for name in shown if name not in names]):
        raise _Problem(f"no column named {', '.join(unknown)}: the columns are {', '.join(names)}", status=2)
    if not shown:
        if state.problem:
            raise state.problem
        return 130 if state.interrupted else 0

    maker = _Rows(names, shown, args.depth, state, chosen=bool(args.columns))
    rows = [maker.row(record) for record in first]
    spare = 0
    if state.went_quiet and args.width and not state.problem:
        spare = args.width - display_width(_table(args, rows, _columns(shown, rows, 0)).render(_renderer(args)).split("\n")[0])
    columns = _columns(shown, rows, spare, args.max_col_width)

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
    return 130 if state.interrupted else 0


def _table(args: argparse.Namespace, data: Any, columns: Any) -> tfmt.Table:
    table = tfmt.ingest(data, columns=columns)
    table.style = args.style
    table.nesting_depth = args.depth
    if args.hide_header:
        table.show_header = False
    return table


def _renderer(args: argparse.Namespace) -> tfmt.BuiltinRenderer:
    return tfmt.BuiltinRenderer(grid=args.grid, palette=args.palette, width=args.width)


def _draw_whole(args: argparse.Namespace, document: Any, out: _Output, state: _State) -> int:
    """Draw a JSON document that has been read completely: as records when it holds records, else as it is."""
    def records(value: Any) -> bool:
        return isinstance(value, list) and bool(value) and all(isinstance(item, dict) for item in value)

    if isinstance(document, dict) and len(document) == 1 and records(next(iter(document.values()))):
        document = next(iter(document.values()))  # {"items": [...]}: the array is the table
    if not records(document):
        return _draw_document(args, document, out)
    args.format, args.detected = "jsonl", False
    return _draw(args, _Ended(), [_compact(row) + "\n" for row in document], out, state)


def _draw_document(args: argparse.Namespace, document: Any, out: _Output) -> int:
    """Draw a whole JSON document of any shape with the library's own guess."""
    columns = args.columns or None
    if isinstance(document, dict) and columns:
        document, columns = {name: document[name] for name in columns if name in document}, None

    def inner(value: Any) -> Any:
        """A row or a column of the document: its values are cells."""
        if isinstance(value, dict):
            return {key: _cell(item, args.depth) for key, item in value.items()}
        return [_cell(item, args.depth) for item in value] if isinstance(value, list) else value

    if isinstance(document, list):
        document = [inner(item) for item in document]
    elif isinstance(document, dict):
        values = list(document.values())
        tabular = bool(values) and (all(isinstance(value, list) for value in values)
                                    or all(isinstance(value, dict) for value in values))
        document = {key: inner(value) if tabular else _cell(value, args.depth) for key, value in document.items()}
    table = _table(args, document, columns)
    drawn = (table.transpose() if args.transpose else table).render(_renderer(args))
    out.write(drawn)
    return 0


def _read_document(args: argparse.Namespace, lines: _Lines, batch: list[str]) -> Any:
    text = "".join(itertools.chain(batch, iter(lines.get, _END))).strip()
    decoder = json.JSONDecoder(parse_float=_Json, parse_int=_Json, parse_constant=_Json)
    documents, at = [], 0
    try:
        while at < len(text):  # usually one document; `jq .` prints several, one after another
            document, at = decoder.raw_decode(text, at)
            documents.append(_spelt(document))
            at = len(text) - len(text[at:].lstrip())
    except ValueError as error:
        raise _Problem(f"not a JSON document ({error}). -f names another format") from None
    return documents[0] if len(documents) == 1 else documents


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
    reading.add_argument("--skip", type=_not_negative, default=0, metavar="N",
                         help="ignore the first N lines (summary lines before the table, as top prints)")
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
    drawing.add_argument("--nested", action="store_true",
                         help="draw nested JSON values as tables inside cells (reads all input first)")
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
    args.all = args.all or args.transpose or bool(args.depth)  # a nested table cannot be fitted after the fact


def main(argv: list[str] | None = None, stdin: Any = None, stdout: Any = None, stderr: Any = None, *,
         quiet: float = QUIET) -> int:
    """Run tfmt; returns the exit status. `stdin` is a binary (or text) stream; `quiet` is in seconds."""
    parser = _parser()
    args = parser.parse_args(argv)
    if args.delimiter == "\\t":
        args.delimiter = "\t"
    if args.delimiter is not None and len(args.delimiter) != 1:
        parser.error("-d/--delimiter must be one character (\\t for a tab)")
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
        for _ in range(args.skip):
            if lines.get() is _END:
                break
        batch = _first_lines(lines, args, quiet, state)
        if args.format is None:  # nothing but blank lines
            status = 0
        elif args.format == "json":
            status = _draw_whole(args, _read_document(args, lines, batch), out, state)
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
    try:
        "╔".encode(sys.stdout.encoding or "ascii")
    except UnicodeEncodeError:
        # A pipe or a file under a locale that cannot write the grid (Windows code pages, LANG=C): write UTF-8,
        # as other tools do. A terminal keeps its own encoding, and main() replaces what it cannot show.
        if not sys.stdout.isatty():
            sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    status = main()
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.flush()
        except (OSError, ValueError):
            pass  # whatever read our output has gone
    # The reader thread may still be waiting on standard input (a live producer that has not finished). A normal
    # exit would then wait for that read, or abort on it; leave at once instead. Everything is flushed.
    os._exit(status)
