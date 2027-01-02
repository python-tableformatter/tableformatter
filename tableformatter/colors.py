"""Colour palettes for table output.

A Palette is a set of escape sequences. TableColors is the 0.1.x global palette: its attributes are what
renderers use when they are not given a palette of their own.
"""
from __future__ import annotations

from dataclasses import dataclass, fields


@dataclass(frozen=True)
class Palette:
    """Escape sequences used to colour a table. Every field defaults to '' (no colour)."""

    text_white: str = ''
    text_yellow: str = ''
    text_red: str = ''
    text_green: str = ''
    text_blue: str = ''
    bg_row: str = ''
    bg_reset: str = ''
    bold: str = ''
    reset: str = ''

    @classmethod
    def for_library(cls, name: str) -> Palette:
        """The palette for 'colored', 'colorama' or 'none'.

        Raises ValueError for any other name, and ImportError when the named library is not installed.
        Note that colored emits no escape sequences when output is not a terminal.
        """
        if name == 'none':
            return cls()
        if name == 'colored':
            try:
                from colored import attr, bg, fg
            except ImportError as error:
                raise ImportError("the 'colored' library is not installed") from error
            return cls(text_white=fg('white'), text_yellow=fg(226), text_red=fg(196), text_green=fg(119),
                       text_blue=fg(27), bg_row=bg(244),
                       bg_reset=attr('reset'),  # colored's docs say bg(0) should do this but it doesn't work right
                       bold=attr('bold'), reset=attr('reset'))
        if name == 'colorama':
            try:
                from colorama import Back, Fore, Style  # type: ignore[import-untyped]
            except ImportError as error:
                raise ImportError("the 'colorama' library is not installed") from error
            return cls(text_white=Fore.WHITE, text_yellow=Fore.LIGHTYELLOW_EX, text_red=Fore.LIGHTRED_EX,
                       text_green=Fore.LIGHTGREEN_EX, text_blue=Fore.LIGHTBLUE_EX, bg_row=Back.LIGHTBLACK_EX,
                       bg_reset=Back.RESET, bold=Style.BRIGHT, reset=Style.NORMAL + Fore.RESET + Back.RESET)
        raise ValueError(f"unknown colour library {name!r}: use 'colored', 'colorama' or 'none'")


# TableColors attribute name -> Palette field name
_ATTRIBUTES = {
    'TEXT_COLOR_WHITE': 'text_white',
    'TEXT_COLOR_YELLOW': 'text_yellow',
    'TEXT_COLOR_RED': 'text_red',
    'TEXT_COLOR_GREEN': 'text_green',
    'TEXT_COLOR_BLUE': 'text_blue',
    'BG_COLOR_ROW': 'bg_row',
    'BG_RESET': 'bg_reset',
    'BOLD': 'bold',
    'RESET': 'reset',
}
assert set(_ATTRIBUTES.values()) == {f.name for f in fields(Palette)}


def _detect_library() -> str:
    """The library 0.1.x picked at import time: colored, then colorama, then none."""
    for name in ('colored', 'colorama'):
        try:
            Palette.for_library(name)
        except ImportError:
            continue
        return name
    return 'none'


class TableColors:
    """The global palette, as class attributes (0.1.x API).

    Renderers without a palette of their own use these values. Assigning an attribute directly still works.
    """

    TEXT_COLOR_WHITE = ''
    TEXT_COLOR_YELLOW = ''
    TEXT_COLOR_RED = ''
    TEXT_COLOR_GREEN = ''
    TEXT_COLOR_BLUE = ''
    BG_COLOR_ROW = ''
    BG_RESET = ''
    BOLD = ''
    RESET = ''

    @classmethod
    def set_color_library(cls, library_name: str) -> None:
        """Manually override the color library being used. Any name other than 'colored' or 'colorama' means none."""
        name = library_name if library_name in ('colored', 'colorama') else 'none'
        palette = Palette.for_library(name)
        for attribute, field_name in _ATTRIBUTES.items():
            setattr(cls, attribute, getattr(palette, field_name))

    @classmethod
    def palette(cls) -> Palette:
        """A snapshot of the current global palette."""
        return Palette(**{field_name: getattr(cls, attribute) for attribute, field_name in _ATTRIBUTES.items()})


TableColors.set_color_library(_detect_library())
