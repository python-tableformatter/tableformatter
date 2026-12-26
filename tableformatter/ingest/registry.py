"""Global, ordered registries of container handlers and item inspectors. Earlier entries win."""
from __future__ import annotations

from .handlers import (
    ContainerHandler,
    DataFrameHandler,
    IterableHandler,
    MappingHandler,
    ObjectHandler,
    RecordHandler,
    SeriesHandler,
    StructuredArrayHandler,
)
from .inspectors import (
    ItemInspector,
    MappingInspector,
    NumpyRowInspector,
    ObjectInspector,
    RecordInspector,
    ScalarInspector,
    SequenceInspector,
    SeriesInspector,
)

# Specific before general: DataFrames, arrays, pydantic models and namedtuples are all iterable too.
HANDLERS: list[ContainerHandler] = [DataFrameHandler(), SeriesHandler(), StructuredArrayHandler(), MappingHandler(),
                                    RecordHandler(),
                                    IterableHandler(), ObjectHandler()]
INSPECTORS: list[ItemInspector] = [SeriesInspector(), ScalarInspector(), MappingInspector(), RecordInspector(),
                                   NumpyRowInspector(),
                                   SequenceInspector(), ObjectInspector()]


def register_handler(handler: ContainerHandler, *, first: bool = True) -> None:
    """Add a handler. With first=True it is tried before the built-in ones."""
    if first:
        HANDLERS.insert(0, handler)
    else:
        HANDLERS.append(handler)


def register_inspector(inspector: ItemInspector, *, first: bool = True) -> None:
    """Add an inspector. With first=True it is tried before the built-in ones."""
    if first:
        INSPECTORS.insert(0, inspector)
    else:
        INSPECTORS.append(inspector)


def unregister_handler(handler: ContainerHandler) -> None:
    """Remove a registered handler (compared by identity). Raises ValueError if it is not registered."""
    _remove(HANDLERS, handler)


def unregister_inspector(inspector: ItemInspector) -> None:
    """Remove a registered inspector (compared by identity). Raises ValueError if it is not registered."""
    _remove(INSPECTORS, inspector)


def _remove(entries: list, entry: object) -> None:
    for index, existing in enumerate(entries):
        if existing is entry:
            del entries[index]
            return
    raise ValueError(f"{entry!r} is not registered")
