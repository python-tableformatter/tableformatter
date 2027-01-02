"""Draw a table for rows that arrive over time, without waiting for the last one.

Column widths depend on every cell, so a stream cannot know them in advance. tfmt.stream() reads the first `sample`
rows, works out the columns and widths from those, and draws them. Every later row is drawn as soon as it
arrives, at the widths already fixed: a wider value wraps or is truncated by its column's wrap mode, and a key
that first appears after the sample is not a column.
"""
from __future__ import annotations

import itertools
from collections.abc import Callable, Iterator, Sequence
from typing import Any

from .colors import Palette
from .ingest import ContainerHandler, IngestOptions, InspectOptions, ItemInspector, _ingest, build_rows, registry
from .ingest.handlers import IterableHandler
from .model import Column, Style
from .render.builtin import BuiltinRenderer
from .render.builtin.grids import Grid


def stream(rows: Any,
           columns: Sequence[str | Column] | None = None,
           *,
           sample: int = 20,
           grid_style: Grid | None = None,
           palette: Palette | str | None = None,
           width: int | str | None = None,
           style: Style | None = None,
           formatters: dict[type, Callable[[Any], str]] | None = None,
           nesting_depth: int = 0,
           row_header: bool = False,
           show_header: bool | None = None,
           properties: bool = True,
           standard_signals: bool = True,
           annotations: bool = True,
           handlers: Sequence[ContainerHandler] = (),
           inspectors: Sequence[ItemInspector] = ()) -> Iterator[str]:
    """Yield a table piece by piece as its rows arrive.

        for chunk in tfmt.stream(records):
            sys.stdout.write(chunk)

    The first chunk holds the top border, the header and the first `sample` rows; then comes one chunk per row;
    the last chunk is the bottom border. Every chunk is whole lines. Joined together, the chunks are exactly
    what tfmt.ingest(rows, columns, sample=sample).render() gives.

    :param rows: an iterable of row items, read lazily. Anything else (a dict, a DataFrame, a single object)
        is not a stream and is drawn whole, as one chunk.
    :param columns: as for ingest()
    :param sample: how many rows to read before drawing, to find the columns and their widths (at least 1)
    :param grid_style: the grid; the default grid when None
    :param palette: colours, as for BuiltinRenderer
    :param width: the most characters a line may take: a number or "terminal", as for BuiltinRenderer
    :param style: table-wide display options (padding, default alignment, maximum column width...)
    :param formatters: type formatters for this table
    :param nesting_depth: draw nested values as tables inside cells, down to this depth
    :param row_header: draw the first column as a header column
    :param show_header: False hides the header; None shows it when any column has one
    The remaining parameters are those of ingest().
    """
    if not isinstance(sample, int) or isinstance(sample, bool) or sample < 1:
        raise ValueError(f"sample must be a whole number of at least 1, not {sample!r}")
    options = IngestOptions(inspect=InspectOptions(properties, standard_signals, annotations),
                            handlers=tuple(handlers), inspectors=tuple(inspectors))
    renderer = BuiltinRenderer(grid=grid_style, palette=palette, width=width)

    def prepared(data: Any) -> Any:
        table = _ingest(data, columns, options)
        if style is not None:
            table.style = style
        if formatters:
            table.formatters = formatters
        table.nesting_depth = nesting_depth
        table.row_header = table.row_header or row_header
        if show_header is not None:
            table.show_header = show_header
        return table

    handler = next(h for h in [*options.handlers, *registry.HANDLERS] if h.matches(rows))
    if type(handler) is not IterableHandler:
        yield from renderer.stream(prepared(rows))  # not a sequence of rows: nothing to stream
        return

    remaining = iter(rows)
    table = prepared(list(itertools.islice(remaining, sample)))
    later = ([row] for row in _rows(remaining, table.columns, options))
    yield from renderer.stream(table, later)


def _rows(items: Iterator[Any], columns: list[Column], options: IngestOptions) -> Iterator[Any]:
    for item in items:
        yield build_rows([item], columns, options)[0]
