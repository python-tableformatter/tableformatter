#!/usr/bin/env python
"""Draw the animated demo at the top of the README (tf.gif).

    uv run --with pillow python examples/make_demo_gif.py

Each frame shows a few lines of code and what they really print: the code is run here, and its output, colour
codes included, is drawn as a terminal would draw it. Needs Pillow and the DejaVu Sans Mono fonts.
"""
import contextlib
import io
import pathlib
import re
import textwrap

from PIL import Image, ImageDraw, ImageFont

FONT_DIRS = ["/usr/share/fonts/truetype/dejavu", "/Library/Fonts", "C:/Windows/Fonts"]
SIZE = 17
SECONDS_PER_FRAME = 3.0
TARGET = pathlib.Path(__file__).parents[1] / "tf.gif"

BACKGROUND, TEXT, DIM, ACCENT, BAR = "#1b1d27", "#d6d9e4", "#7f8599", "#7aa2f7", "#262938"
COLOURS = {30: "#3b3f51", 31: "#f7768e", 32: "#9ece6a", 33: "#e0af68", 34: "#7aa2f7", 35: "#bb9af7", 36: "#7dcfff",
           37: "#c8ccd8", 90: "#565b70", 91: "#ff8fa3", 92: "#b5e48c", 93: "#ffd480", 94: "#8fb8ff", 95: "#d0b3ff",
           96: "#9be0ff", 97: "#ffffff"}
BACKGROUNDS = {100: "#2c3042", 40: "#12131a"}

SETUP = '''
import dataclasses, datetime, enum, sys
from typing import Annotated
import tableformatter as tfmt
tfmt.TableColors.set_color_library("colorama")
tfmt.set_default_grid(tfmt.AlternatingRowGrid())
RED, GREEN = tfmt.TableColors.TEXT_COLOR_RED, tfmt.TableColors.TEXT_COLOR_GREEN
servers = [
    {"host": "web-1", "cpu": 0.42, "memory": 6_871_947_673, "up": True},
    {"host": "web-2", "cpu": 0.97, "memory": 15_032_385_536, "up": True},
    {"host": "db-1", "cpu": 0.18, "memory": 68_719_476_736, "up": False},
]
orders = [
    {"id": 1001, "customer": {"name": "Ann", "tier": "gold"},
     "items": [{"sku": "W-1", "qty": 2, "price": 9.5}, {"sku": "S-9", "qty": 1, "price": 120.0}]},
    {"id": 1002, "customer": {"name": "Bo", "tier": "basic"},
     "items": [{"sku": "W-1", "qty": 12, "price": 9.5}]},
]
notes = [
    ("Widget", "A small part used in the assembly of larger parts, shipped in boxes of twelve"),
    ("Sprocket", "Toothed wheel that meshes with a chain or track"),
]
def readings():
    yield from [("09:00:01", "web-1", "started"), ("09:00:04", "db-1", "replica lag 4s"),
                ("09:00:09", "web-2", "cpu above 95% for five minutes")]
'''

FRAMES = [
    ("Hand it almost any Python data", '''
        servers = [{"host": "web-1", "cpu": 0.42, "memory": 6871947673, "up": True},
                   {"host": "web-2", "cpu": 0.97, ...}, ...]

        print(tfmt.generate_table(servers))
    ''', "print(tfmt.generate_table(servers))"),
    ("Choose and format columns", '''
        columns = [
            "host",
            tfmt.Column("CPU", attrib="cpu", formatter="{:.0%}".format,
                        cell_halign=tfmt.ColumnAlignment.AlignRight),
            tfmt.Column("Memory", attrib="memory", formatter=tfmt.FormatBytes(),
                        cell_halign=tfmt.ColumnAlignment.AlignRight),
        ]
        rows = [tfmt.Row(s, text_color=RED) if s["cpu"] > 0.9 else s for s in servers]
        print(tfmt.generate_table(rows, columns))
    ''', None),
    ("Classes can describe themselves", '''
        @dataclasses.dataclass
        class File:
            name: Annotated[str, tfmt.Col("File", width=14,
                                          wrap_mode=tfmt.WrapMode.TRUNCATE_MIDDLE)]
            size: Annotated[int, tfmt.Col("Size", formatter=tfmt.FormatBytes(),
                                          align=tfmt.ColumnAlignment.AlignRight)]
            checksum: str = dataclasses.field(default="", repr=False)   # hidden

            @property
            @tfmt.column("Kind")
            def kind(self):
                return self.name.rsplit(".", 1)[-1]

        print(tfmt.generate_table([File("annual report v3.pdf", 3_400_000),
                                   File("notes.txt", 812)]))
    ''', None),
    ("Nested data: tables inside cells, or flattened", '''
        table = tfmt.ingest(orders)          # dicts holding a dict and a list of dicts
        table.nesting_depth = 1
        print(table.render())

        table = tfmt.ingest(orders, ["id", tfmt.Column("customer", nesting="flatten")])
        print(table.render())
    ''', None),
    ("A table model you can change, and transpose", '''
        table = tfmt.ingest(servers)
        table.columns[2].formatter = tfmt.FormatBytes()
        table.formatters[bool] = lambda up: "yes" if up else "NO"
        table.rows[2].style.text_color = RED
        table.row_header = True
        print(table.render())
        print(table.transpose().render())
    ''', None),
    ("Fit a width, and stream rows as they arrive", '''
        table = tfmt.ingest(notes, ["Item", "Description"])
        table.max_table_width = 44                 # or BuiltinRenderer(width="terminal")
        print(table.render())

        for chunk in tfmt.stream(readings(), ["Time", "Host", "Event"], sample=1,
                                 grid_style=tfmt.FancyGrid()):
            sys.stdout.write(chunk)                # widths are fixed by the first row
    ''', None),
    ("Or draw it with Rich", '''
        import rich.box

        table = tfmt.ingest(servers)
        table.columns[2].formatter = tfmt.FormatBytes()
        table.rows[1].style.text_color = RED
        print(table.render(tfmt.RichRenderer(box=rich.box.ROUNDED, color=True, title="Servers")))
    ''', None),
]

SGR = re.compile(r"\x1b\[([0-9;]*)m")


def font(bold=False):
    name = "DejaVuSansMono-Bold.ttf" if bold else "DejaVuSansMono.ttf"
    for directory in FONT_DIRS:
        path = pathlib.Path(directory) / name
        if path.exists():
            return ImageFont.truetype(str(path), SIZE)
    raise SystemExit(f"{name} not found: install the DejaVu fonts")


def run(code):
    """What the code prints."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        exec(compile(SETUP + textwrap.dedent(code), "<demo>", "exec"), {"__name__": "demo"})  # noqa: S102
    return out.getvalue().rstrip("\n")


def cells(text):
    """Lines of (character, foreground, background, bold) from text with colour codes."""
    lines, line = [], []
    foreground, background, bold = TEXT, None, False
    position = 0
    for match in [*SGR.finditer(text), None]:
        end = match.start() if match else len(text)
        for char in text[position:end]:
            if char == "\n":
                lines.append(line)
                line = []
            else:
                line.append((char, foreground, background, bold))
        if match is None:
            break
        position = match.end()
        for code in [int(part) for part in match.group(1).split(";") if part] or [0]:
            if code == 0:
                foreground, background, bold = TEXT, None, False
            elif code == 1:
                bold = True
            elif code == 22:
                bold = False
            elif code == 39:
                foreground = TEXT
            elif code == 49:
                background = None
            elif code in COLOURS:
                foreground = COLOURS[code]
            elif code in BACKGROUNDS:
                background = BACKGROUNDS[code]
    lines.append(line)
    return lines


def plain(text, colour):
    return [[(char, colour, None, False) for char in line] for line in text.split("\n")]


def main():
    regular, bold = font(), font(bold=True)
    ascent, descent = regular.getmetrics()
    cell_width, cell_height = round(regular.getlength("M")), ascent + descent
    margin, bar = 18, cell_height + 16

    pages = []
    for title, shown, executed in FRAMES:
        shown = textwrap.dedent(shown).strip("\n")
        output = run(executed if executed is not None else shown)
        pages.append((title, [*plain(shown, DIM), [], *cells(output)]))
    columns = max(len(line) for _, lines in pages for line in lines)
    rows = max(len(lines) for _, lines in pages)
    size = (columns * cell_width + 2 * margin, rows * cell_height + bar + 2 * margin)

    images = []
    for number, (title, lines) in enumerate(pages, start=1):
        image = Image.new("RGB", size, BACKGROUND)
        draw = ImageDraw.Draw(image)
        draw.rectangle([0, 0, size[0], bar], fill=BAR)
        draw.text((margin, 8), "tableformatter", font=bold, fill=ACCENT)
        draw.text((margin + 16 * cell_width, 8), title, font=bold, fill=TEXT)
        counter = f"{number}/{len(pages)}"
        draw.text((size[0] - margin - len(counter) * cell_width, 8), counter, font=regular, fill=DIM)
        for y, line in enumerate(lines):
            top = bar + margin + y * cell_height
            for x, (char, foreground, background, is_bold) in enumerate(line):
                left = margin + x * cell_width
                if background:
                    draw.rectangle([left, top, left + cell_width - 1, top + cell_height - 1], fill=background)
                if char != " ":
                    draw.text((left, top), char, font=bold if is_bold else regular, fill=foreground)
        images.append(image.quantize(colors=64, dither=Image.Dither.NONE))

    images[0].save(TARGET, save_all=True, append_images=images[1:], duration=int(SECONDS_PER_FRAME * 1000), loop=0,
                   optimize=True)
    print(f"wrote {TARGET.name}: {len(images)} frames, {size[0]}x{size[1]}, {TARGET.stat().st_size // 1024} KB")
    return images


if __name__ == "__main__":
    main()
