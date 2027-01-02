"""Text measuring, wrapping and padding for the built-in renderer."""
import re
import textwrap as textw

from wcwidth import wcswidth

from ...model import ColumnAlignment

ANSI_ESCAPE_RE = re.compile(r'\x1b[^m]*m')
SGR_RE = re.compile(r'\x1b\[[0-9;:]*m')  # colour and style codes
SGR_RESETS = ('\x1b[m', '\x1b[0m')
TAB_WIDTH = 4
ELLIPSIS = '…'


def text_wrap(text: str, width: int=70) -> list[str]:
    """Wrap a single paragraph of text, returning a list of wrapped lines.

    Reformat the single paragraph in 'text' so it fits in lines of no
    more than 'width' columns, and return a list of wrapped lines.  By
    default, tabs in 'text' are expanded with string.expandtabs(), and
    all other whitespace characters (including newline) are converted to
    space.  See TextWrapper class for available keyword args to customize
    wrapping behaviour.
    """
    w = TableTextWrapper(width=width)
    return w.wrap(text)


def ansi_wcswidth(text):
    """Wraps wcswidth() with stripping of escape characters"""
    if text.isascii() and text.isprintable():
        return len(text)  # plain text: no escape sequences, no wide characters (most cells)
    stripped = ANSI_ESCAPE_RE.sub('', text)
    return wcswidth(stripped)


# noinspection PyProtectedMember
class TableTextWrapper(textw.TextWrapper):
    """Internal textwrapper with customized behavior"""
    _whitespace = textw._whitespace + '\\/'  # type: ignore[attr-defined]

    word_punct = r'[\w!"\'&.,?]'
    letter = r'[^\d\W]'
    whitespace = r'[%s]' % re.escape(_whitespace)
    nowhitespace = '[^' + whitespace[1:]
    wordsep_re = re.compile(r'''
        ( # any whitespace
          %(ws)s+
        | # em-dash between words
          (?<=%(wp)s) -{2,} (?=\w)
        | # word, possibly hyphenated
          %(nws)s+? (?:
            # hyphenated word
              -(?: (?<=%(lt)s{2}-) | (?<=%(lt)s-%(lt)s-))
              (?= %(lt)s -? %(lt)s)
            | # end of word
              (?=%(ws)s|\Z)
            | # em-dash
              (?<=%(wp)s) (?=-{2,}\w)
            )
        )''' % {'wp': word_punct, 'lt': letter,
                'ws': whitespace, 'nws': nowhitespace},
        re.VERBOSE)
    del word_punct, letter, nowhitespace

    # This less funky little regex just split on recognized spaces. E.g.
    #   "Hello there -- you goof-ball, use the -b option!"
    # splits into
    #   Hello/ /there/ /--/ /you/ /goof-ball,/ /use/ /the/ /-b/ /option!/
    wordsep_simple_re = re.compile(r'(%s+)' % whitespace)
    del whitespace

    def __init__(self, width: int = 70, initial_indent: str = '', subsequent_indent: str = ''):
        super().__init__(tabsize=TAB_WIDTH,
                         width=width,
                         initial_indent=initial_indent,
                         subsequent_indent=subsequent_indent)

    def wrap(self, text: str) -> list[str]:
        """Wrap the text. Colour codes take no room and are never split; each line that is coloured starts with
        the codes in force and ends with a reset, so the colour stays inside its cell (issue #48)."""
        if not SGR_RE.search(text):
            return super().wrap(text)

        # Wrap the visible text only, remembering where each code sat in it.
        text = self._munge_whitespace(text)
        codes: dict[int, list[str]] = {}
        removed = 0
        for match in SGR_RE.finditer(text):
            codes.setdefault(match.start() - removed, []).append(match.group())
            removed += len(match.group())
        plain = SGR_RE.sub('', text)
        lines = super().wrap(plain)

        active: list[str] = []  # the codes in force at the point reached

        def passed(position: int) -> list[str]:
            here = codes.get(position, [])
            for code in here:
                if code in SGR_RESETS:
                    active.clear()
                else:
                    active.append(code)
            return here

        wrapped, offset = [], 0
        for index, line in enumerate(lines):
            indent = self.subsequent_indent if index else self.initial_indent
            body = line[len(indent):] if line.startswith(indent) else line
            start = plain.index(body, offset)  # the wrapper may have dropped whitespace before this line
            end = start + len(body)
            for position in range(offset, start + 1):
                passed(position)
            parts = [line[:len(line) - len(body)], *active]
            for position in range(start, end):
                if position > start:
                    parts.extend(passed(position))
                parts.append(plain[position])
            if index == len(lines) - 1:  # codes after the last visible character, usually a reset
                for position in range(end, len(plain) + 1):
                    parts.extend(passed(position))
            if active:
                parts.append(SGR_RESETS[1])
            wrapped.append(''.join(parts))
            offset = end
        return wrapped

    def _split(self, text):
        """_split(text : string) -> [string]

        Split the text to wrap into indivisible chunks.  Chunks are
        not quite the same as words; see _wrap_chunks() for full
        details.  As an example, the text
          Look, goof-ball -- use the -b option!
        breaks into the following chunks:
          'Look,', ' ', 'goof-', 'ball', ' ', '--', ' ',
          'use', ' ', 'the', ' ', '-b', ' ', 'option!'
        if break_on_hyphens is True, or in:
          'Look,', ' ', 'goof-ball', ' ', '--', ' ',
          'use', ' ', 'the', ' ', '-b', ' ', option!'
        otherwise.
        """
        if self.break_on_hyphens is True:
            chunks = self.wordsep_re.split(text)
        else:
            chunks = self.wordsep_simple_re.split(text)
        chunks = [c for c in chunks if c]
        return chunks

    def _handle_long_word(self, reversed_chunks, cur_line, cur_len, width):
        """_handle_long_word(chunks : [string],
                             cur_line : [string],
                             cur_len : int, width : int)

        Handle a chunk of text (most likely a word, not whitespace) that
        is too long to fit in any line.
        """
        # Figure out when indent is larger than the specified width, and make
        # sure at least one character is stripped off on every pass
        if width < 1:
            space_left = 1
        else:
            space_left = width - cur_len

        # If we're allowed to break long words, then do so: put as much
        # of the next chunk onto the current line as will fit.
        if self.break_long_words:
            shard_length = space_left
            shard = reversed_chunks[-1][:shard_length]
            while ansi_wcswidth(shard) > space_left and shard_length > 0:
                shard_length -= 1
                shard = reversed_chunks[-1][:shard_length]
            if shard_length == 0 and not cur_line:
                # Not even one character fits (a wide character in a narrow column). Take one anyway,
                # or wrapping would never make progress. 0.1.x looped forever here.
                shard_length = 1
                shard = reversed_chunks[-1][:1]
            if shard_length > 0:
                cur_line.append(shard)
                reversed_chunks[-1] = reversed_chunks[-1][shard_length:]

        # Otherwise, we have to preserve the long word intact.  Only add
        # it to the current line if there's nothing already there --
        # that minimizes how much we violate the width constraint.
        elif not cur_line:
            cur_line.append(reversed_chunks.pop())

        # If we're not allowed to break long words, and there's already
        # text on the current line, do nothing.  Next time through the
        # main loop of _wrap_chunks(), we'll wind up here again, but
        # cur_len will be zero, so the next line will be entirely
        # devoted to the long word that we can't handle right now.

    def _wrap_chunks(self, chunks):
        """_wrap_chunks(chunks : [string]) -> [string]

        Wrap a sequence of text chunks and return a list of lines of
        length 'self.width' or less.  (If 'break_long_words' is false,
        some lines may be longer than this.)  Chunks correspond roughly
        to words and the whitespace between them: each chunk is
        indivisible (modulo 'break_long_words'), but a line break can
        come between any two chunks.  Chunks should not have internal
        whitespace; ie. a chunk is either all whitespace or a "word".
        Whitespace chunks will be removed from the beginning and end of
        lines, but apart from that whitespace is preserved.
        """
        lines = []
        if self.width <= 0:
            raise ValueError("invalid width %r (must be > 0)" % self.width)
        if self.max_lines is not None:
            if self.max_lines > 1:
                indent = self.subsequent_indent
            else:
                indent = self.initial_indent
            if ansi_wcswidth(indent) + ansi_wcswidth(self.placeholder.lstrip()) > self.width:
                raise ValueError("placeholder too large for max width")

        # Arrange in reverse order so items can be efficiently popped
        # from a stack of chucks.
        chunks.reverse()

        while chunks:

            # Start the list of chunks that will make up the current line.
            # cur_len is just the length of all the chunks in cur_line.
            cur_line = []
            cur_len = 0

            # Figure out which static string will prefix this line.
            if lines:
                indent = self.subsequent_indent
            else:
                indent = self.initial_indent

            # Maximum width for this line.
            width = self.width - ansi_wcswidth(indent)

            # First chunk on line is whitespace -- drop it, unless this
            # is the very beginning of the text (ie. no lines started yet).
            if self.drop_whitespace and chunks[-1].strip() == '' and lines:
                del chunks[-1]

            while chunks:
                length = ansi_wcswidth(chunks[-1])

                # Can at least squeeze this chunk onto the current line.
                if cur_len + length <= width:
                    cur_line.append(chunks.pop())
                    cur_len += length

                # Nope, this line is full.
                else:
                    break

            # The current line is full, and the next chunk is too big to
            # fit on *any* line (not just this one).
            if chunks and ansi_wcswidth(chunks[-1]) > width:
                self._handle_long_word(chunks, cur_line, cur_len, width)
                cur_len = sum(map(len, cur_line))

            # If the last chunk on this line is all whitespace, drop it.
            if self.drop_whitespace and cur_line and cur_line[-1].strip() == '':
                cur_len -= ansi_wcswidth(cur_line[-1])
                del cur_line[-1]

            if cur_line:
                if (self.max_lines is None or len(lines) + 1 < self.max_lines
                        or ((not chunks or (self.drop_whitespace and len(chunks) == 1 and not chunks[0].strip()))
                        and cur_len <= width)):
                    # Convert current line back to a string and store it in
                    # list of all lines (return value).
                    lines.append(indent + ''.join(cur_line))
                else:
                    while cur_line:
                        if cur_line[-1].strip() and cur_len + ansi_wcswidth(self.placeholder) <= width:
                            cur_line.append(self.placeholder)
                            lines.append(indent + ''.join(cur_line))
                            break
                        cur_len -= ansi_wcswidth(cur_line[-1])
                        del cur_line[-1]
                    else:
                        if lines:
                            prev_line = lines[-1].rstrip()
                            if ansi_wcswidth(prev_line) + ansi_wcswidth(self.placeholder) <= self.width:
                                lines[-1] = prev_line + self.placeholder
                                break
                        lines.append(indent + self.placeholder.lstrip())
                    break

        return lines


def translate_tabs(text: str) -> str:
    """Translate tab characters into spaces for measurement"""
    tabpos = text.find('\t')
    while tabpos >= 0:
        before_text = text[:tabpos]
        after_text = text[tabpos + 1:]
        before_width = ansi_wcswidth(before_text)
        tab_pad = TAB_WIDTH - (before_width % TAB_WIDTH)
        text = before_text + '{: <{width}}'.format('', width=tab_pad) + after_text

        tabpos = text.find('\t')
    return text


def display_width(text: str) -> int:
    """Returns the printable width of a string accounting for escape characters and wide-display unicode characters"""
    if text.isascii() and text.isprintable():
        return len(text)  # plain text: no tabs, no escape sequences, no wide characters (most cells)
    return ansi_wcswidth(translate_tabs(text))


def pad_to_width(text: str, pad_char: str, align: ColumnAlignment | str | None, width: int) -> str:
    """Returns a string padded out to the specified width"""
    if text.isascii() and text.isprintable():
        text_width = len(text)
    else:
        text = translate_tabs(text)
        text_width = ansi_wcswidth(text)
    diff = width - text_width
    if text_width >= width:
        return text
    if (align is ColumnAlignment.AlignLeft or align is None) and len(pad_char) == 1:
        return text + pad_char * diff  # the usual case
    if align is ColumnAlignment.AlignRight and len(pad_char) == 1:
        return pad_char * diff + text

    if align in (ColumnAlignment.AlignLeft, ColumnAlignment.AlignLeft.format_string()):
        out_text = text
        out_text += '{:{pad}<{width}}'.format('', pad=pad_char, width=diff)
    elif align in (ColumnAlignment.AlignRight, ColumnAlignment.AlignRight.format_string()):
        out_text = '{:{pad}<{width}}'.format('', pad=pad_char, width=diff)
        out_text += text
    elif align in (ColumnAlignment.AlignCenter, ColumnAlignment.AlignCenter.format_string()):
        lead_pad = diff // 2
        tail_pad = diff - lead_pad

        out_text = '{:{pad}<{width}}'.format('', pad=pad_char, width=lead_pad)
        out_text += text
        out_text += '{:{pad}<{width}}'.format('', pad=pad_char, width=tail_pad)
    else:
        out_text = text
        out_text += '{:{pad}<{width}}'.format('', pad=pad_char, width=diff)

    return out_text
