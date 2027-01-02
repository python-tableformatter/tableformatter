"""Item inspectors: decide what the columns of a row item are.

An inspector may return the same Column objects for many items (they are templates): ingest copies the ones it
keeps. Columns found on different rows are merged by their accessors.
"""
from __future__ import annotations

import dataclasses
import sys
from collections.abc import Mapping, Sequence
from typing import Any, Protocol

from .. import describe
from ..model import AttrAccessor, Column, KeyAccessor, PositionAccessor, ScalarAccessor, is_record, is_scalar, is_series


class ItemInspector(Protocol):
    def matches(self, item: Any) -> bool:
        ...

    def columns(self, item: Any) -> list[Column]:
        """The columns this item contributes, each with an accessor."""
        ...


@dataclasses.dataclass(frozen=True)
class InspectOptions:
    """Switches for the built-in inspectors, set per ingest() call."""

    properties: bool = True
    """Include the properties of plain objects."""
    standard_signals: bool = True
    """Read what dataclasses, attrs and pydantic say about fields (repr=False, title, description...)."""
    annotations: bool = True
    """Read tableformatter's own annotations (tfmt.Col, "tableformatter" metadata, @tfmt.column, __tableformatter__)."""


_CACHE_LIMIT = 1024


class _Configurable:
    """A built-in inspector: ingest() gives it the options of the call."""

    def __init__(self, options: InspectOptions | None = None) -> None:
        self.options = options or InspectOptions()
        self._cache: dict[Any, list[Column]] = {}

    def _remember(self, key: Any, columns: list[Column]) -> list[Column]:
        if len(self._cache) >= _CACHE_LIMIT:
            self._cache.clear()  # bounded: data with ever-changing keys must not grow this for ever
        self._cache[key] = columns
        return columns

    def configure(self, options: InspectOptions) -> Any:
        return self if options == self.options else type(self)(options)

    def _info(self, kind: type) -> describe.ClassInfo:
        options = self.options
        return describe.class_info(kind, options.standard_signals, options.annotations, options.properties)


_VALUE_COLUMN = Column(None, accessor=ScalarAccessor())


class ScalarInspector:
    """Text, numbers, dates, None and anything else with no fields: a single value column."""

    def matches(self, item: Any) -> bool:
        return is_scalar(item)

    def columns(self, item: Any) -> list[Column]:
        return [_VALUE_COLUMN]


class MappingInspector(_Configurable):
    """Dicts and other mappings: their keys."""

    def matches(self, item: Any) -> bool:
        return isinstance(item, Mapping)

    def columns(self, item: Any) -> list[Column]:
        try:
            keys = tuple(item)
            found = self._cache.get(keys)
        except TypeError:  # an unhashable key cannot happen in a dict, but a Mapping may do anything
            return [_key_column(key) for key in item]
        if found is None:
            found = self._remember(keys, [_key_column(key) for key in keys])
        return found


def _key_column(key: Any) -> Column:
    if isinstance(key, str):
        return Column(key, accessor=AttrAccessor(key))  # the same column as an attribute of that name
    return Column(str(key), accessor=KeyAccessor(key))


class RecordInspector(_Configurable):
    """Dataclasses, attrs classes, pydantic models and namedtuples: declared fields in declared order."""

    def matches(self, item: Any) -> bool:
        return is_record(item)

    def columns(self, item: Any) -> list[Column]:
        info = self._info(type(item))
        extra = getattr(item, "__pydantic_extra__", None)  # values a pydantic model took beyond its fields
        if not extra or not isinstance(extra, Mapping):
            return [*info.fields, *info.properties]
        key = (type(item), tuple(extra))
        found = self._cache.get(key)
        if found is None:
            names = [name for name in extra if isinstance(name, str)]
            found = self._remember(key, [*info.fields, *map(_key_column, names), *info.properties])
        return found


class NumpyRowInspector:
    """Rows of a numpy array of two or more dimensions: one column per position, with no header.

    Past two dimensions, each cell holds what is left: an array, shown as text.
    """

    def matches(self, item: Any) -> bool:
        numpy = sys.modules.get("numpy")
        return numpy is not None and isinstance(item, numpy.ndarray) and item.ndim >= 1

    def columns(self, item: Any) -> list[Column]:
        return _positions(len(item))


class SequenceInspector:
    """Plain tuples and lists: one column per position, with no header."""

    def matches(self, item: Any) -> bool:
        return isinstance(item, Sequence) and not isinstance(item, (str, bytes, bytearray))

    def columns(self, item: Any) -> list[Column]:
        return _positions(len(item))


_POSITIONS: list[Column] = []


def _positions(count: int) -> list[Column]:
    while len(_POSITIONS) < count:
        _POSITIONS.append(Column(None, accessor=PositionAccessor(len(_POSITIONS))))
    return _POSITIONS[:count]


class ObjectInspector(_Configurable):
    """Any other object: what its class declares, then public instance attributes, then properties. Never methods."""

    def matches(self, item: Any) -> bool:
        return True

    def columns(self, item: Any) -> list[Column]:
        kind = type(item)
        attributes = tuple(getattr(item, "__dict__", ()))
        key = (kind, attributes)
        options = self.options
        try:
            found = self._cache.get(key)
        except TypeError:  # a class that cannot be hashed
            info = describe.class_info(kind, options.standard_signals, options.annotations, options.properties,
                                       attributes)
            return [*info.fields, *info.properties]
        if found is None:
            info = describe.class_info(kind, options.standard_signals, options.annotations, options.properties,
                                       attributes)
            found = self._remember(key, [*info.fields, *info.properties])
        return found


class SeriesInspector:
    """A pandas Series as a row (one row of DataFrame.iterrows(), say): its index labels are the columns."""

    def matches(self, item: Any) -> bool:
        return is_series(item)

    def columns(self, item: Any) -> list[Column]:
        return [Column(str(label), accessor=KeyAccessor(label)) for label in item.index]
