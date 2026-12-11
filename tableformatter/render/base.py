"""The interface every renderer implements."""
from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from ..model import Table


class Renderer(Protocol):
    def render(self, table: Table) -> str:
        """Return the whole table as a string."""
        ...
