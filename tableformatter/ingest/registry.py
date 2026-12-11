"""Global, ordered registries of container handlers and item inspectors. Earlier entries win."""
from __future__ import annotations

from .handlers import ContainerHandler, DataFrameHandler, DictOfColumnsHandler, IterableHandler, StructuredArrayHandler
from .inspectors import ItemInspector, NumpyRowInspector, SequenceInspector

# DataFrames and numpy arrays are iterable too, so their handlers must come before IterableHandler.
HANDLERS: list[ContainerHandler] = [DictOfColumnsHandler(), DataFrameHandler(), StructuredArrayHandler(), IterableHandler()]
INSPECTORS: list[ItemInspector] = [NumpyRowInspector(), SequenceInspector()]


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
