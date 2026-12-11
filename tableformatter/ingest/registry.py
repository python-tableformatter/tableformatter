"""Global, ordered registries of container handlers and item inspectors. Earlier entries win."""
from __future__ import annotations

from .handlers import ContainerHandler, IterableHandler
from .inspectors import ItemInspector, SequenceInspector

HANDLERS: list[ContainerHandler] = [IterableHandler()]
INSPECTORS: list[ItemInspector] = [SequenceInspector()]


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
