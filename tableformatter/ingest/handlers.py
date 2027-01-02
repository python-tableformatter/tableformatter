"""Container handlers: decide what the rows of an input are."""
from __future__ import annotations

import sys
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any, Protocol

from ..model import Column, IndexAccessor, ItemAccessor, is_record, is_scalar, is_series


@dataclass
class Extracted:
    """What a container handler found: the row items and, when the container names them, the columns."""

    items: list[Any]
    columns: list[Column] | None = None
    """The columns, when the container itself names them. None: inspect the items."""
    keys: list[Any] | None = None
    """One key per item, shown as a first column (the keys of a dict of rows)."""
    row_header: bool = False
    """Draw the first column as a header column."""
    fields: bool = False
    """The items are the fields of one thing, not records: see Table.fields_in_rows."""


class ContainerHandler(Protocol):
    def matches(self, data: Any) -> bool:
        """Cheap check: is this input a shape this handler understands?"""
        ...

    def extract(self, data: Any) -> Extracted:
        """Return the row items, and the columns if the container knows them. One-shot iterables are read here, once."""
        ...


class IterableHandler:
    """Any iterable of row items. Strings, bytes and mappings are not treated as rows."""

    def matches(self, data: Any) -> bool:
        return isinstance(data, Iterable) and not isinstance(data, (str, bytes, bytearray, Mapping))

    def extract(self, data: Any) -> Extracted:
        try:
            return Extracted(list(data))
        except Exception:  # iterable by its type, but not in fact (a 0-d array, a write-only file): one row
            return Extracted([data])


class MappingHandler:
    """Dicts and other mappings. What the values are decides the shape:

    - all lists or tuples of one length: the keys are columns, one row per position (as in 0.1.x);
    - any plain value among them, None aside (a record, like a JSON object): one row per key, with the key and its value;
    - otherwise (all objects, dicts, or lists of different lengths): one row per key, the key first, then the
      value's own columns.
    """

    def matches(self, data: Any) -> bool:
        return isinstance(data, Mapping)

    def extract(self, data: Any) -> Extracted:
        values = list(data.values())
        if all(isinstance(value, (list, tuple)) for value in values) and len({len(value) for value in values}) <= 1:
            columns = [Column(str(key), accessor=IndexAccessor(i)) for i, key in enumerate(data)]
            return Extracted(list(zip(*values, strict=True)), columns)
        # None says nothing either way: {"a": {...}, "b": None} is still a row per key.
        if any(value is not None and is_scalar(value) for value in values) or all(value is None for value in values):
            return Extracted(values, [Column(None, accessor=ItemAccessor())], keys=list(data), row_header=True,
                             fields=True)
        return Extracted([{} if value is None else value for value in values], keys=list(data), row_header=True)


class RecordHandler:
    """One dataclass, attrs, pydantic or namedtuple instance on its own: a table with one row."""

    def matches(self, data: Any) -> bool:
        return is_record(data)

    def extract(self, data: Any) -> Extracted:
        return Extracted([data])


class ObjectHandler:
    """Anything that is not a container: a table with one row. None is no data: an empty table."""

    def matches(self, data: Any) -> bool:
        return True

    def extract(self, data: Any) -> Extracted:
        return Extracted([] if data is None else [data])


class SeriesHandler:
    """A pandas Series on its own: one row per index label, with the label and its value."""

    def matches(self, data: Any) -> bool:
        return is_series(data)

    def extract(self, data: Any) -> Extracted:
        return Extracted(list(data), [Column(None, accessor=ItemAccessor())], keys=list(data.index), row_header=True)


class DataFrameHandler:
    """pandas DataFrames: their column labels become headers. The index is not shown, as in 0.1.x."""

    def matches(self, data: Any) -> bool:
        pandas = sys.modules.get("pandas")  # never import pandas just to check
        return pandas is not None and isinstance(data, pandas.DataFrame)

    def extract(self, data: Any) -> Extracted:
        columns = [Column(str(label), accessor=IndexAccessor(i)) for i, label in enumerate(data.columns)]
        return Extracted(list(data.itertuples(index=False, name=None)), columns)


class StructuredArrayHandler:
    """numpy structured and record arrays: their field names become headers."""

    def matches(self, data: Any) -> bool:
        numpy = sys.modules.get("numpy")  # never import numpy just to check
        return (numpy is not None and isinstance(data, numpy.ndarray) and data.dtype.names is not None
                and data.ndim == 1)

    def extract(self, data: Any) -> Extracted:
        columns = [Column(name, accessor=IndexAccessor(i)) for i, name in enumerate(data.dtype.names)]
        return Extracted(list(data), columns)
