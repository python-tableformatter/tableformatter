"""Random tables drawn by 0.1.x and by the v2 core (through compat.legacy_table) must be identical."""
import random

import pytest

import tableformatter as tf
from tableformatter import _legacy
from tableformatter.compat import legacy_table
from tableformatter.model import ColumnAlignment, WrapMode

TEXT = ["a", "word", "longer words that wrap", "multi\nline\ntext", "日本語", "tab\there", "", None]
NUMBERS = [0, 7, 12345, 1234567, None]
ALIGN_H = [ColumnAlignment.AlignLeft, ColumnAlignment.AlignCenter, ColumnAlignment.AlignRight]
ALIGN_V = [ColumnAlignment.AlignTop, ColumnAlignment.AlignCenter, ColumnAlignment.AlignBottom]
CASES = 300


def _summary(row):
    return f"<{type(row).__name__}>"


def _none_marker(value):
    return "n/a" if value is None else str(value)


def _tag_by_length(row):
    size = len(vars(row)) if isinstance(row, Obj) else len(row) if hasattr(row, "__len__") else 1
    return {"row.color.fore": "<T>"} if size % 2 else {}


class Obj:
    def __init__(self, values):
        for i, value in enumerate(values):
            setattr(self, f"f{i}", value)


def _case(rng):
    ncols = rng.randint(1, 6)
    kinds = [rng.choice(["text", "number"]) for _ in range(ncols)]
    rows = []
    for _ in range(rng.randint(0, 8)):
        values = [rng.choice(TEXT if kind == "text" else NUMBERS) for kind in kinds]
        rows.append(values)

    use_objects = rng.random() < 0.25
    columns = []
    for i, kind in enumerate(kinds):
        options = {}
        if rng.random() < 0.4:
            options["width"] = rng.randint(0, 12)
        if rng.random() < 0.4:
            options["wrap_mode"] = rng.choice(list(WrapMode))
        if rng.random() < 0.3:
            options["cell_padding"] = rng.randint(0, 3)
        if rng.random() < 0.2:
            options["wrap_prefix"] = rng.choice(["", ">", " » "])
        for name, choices in (("header_halign", ALIGN_H), ("header_valign", ALIGN_V),
                              ("cell_halign", ALIGN_H), ("cell_valign", ALIGN_V)):
            if rng.random() < 0.25:
                options[name] = rng.choice(choices)
        if kind == "number" and rng.random() < 0.4:
            options["formatter"] = tf.FormatCommas()
        if rng.random() < 0.15:
            options["obj_formatter"] = _summary
            options.pop("formatter", None)  # FormatCommas cannot format the summary text
        elif use_objects:
            options["attrib"] = f"f{i}" if rng.random() < 0.9 else "absent"
            if rng.random() < 0.3:
                options["formatter"] = _none_marker
        columns.append(tf.Column(f"Header {i}" if rng.random() < 0.7 else "H", **options))

    entries = []
    for values in rows:
        if not use_objects and rng.random() < 0.2:
            values = values[: rng.randint(0, len(values))]  # a short row
        if use_objects:
            item = Obj(values) if rng.random() < 0.8 else {f"f{i}": value for i, value in enumerate(values)}
        else:
            item = tuple(values) if rng.random() < 0.8 else list(values)
        if rng.random() < 0.3 and len(values) == ncols:  # 0.1.x reads tf.Row() options only from full rows
            item = tf.Row(item, text_color="<C>") if use_objects else tf.Row(*item, text_color="<C>")
        entries.append(item)

    if not use_objects and rng.random() < 0.15:
        columns = None
    grid = rng.choice([tf.FancyGrid(), tf.SparseGrid(), tf.AlternatingRowGrid("", "")])
    options = {}
    if columns is not None and not use_objects and rng.random() < 0.5:
        options = {"cell_padding": rng.randint(0, 3), "max_column_width": rng.randint(0, 10),
                   "default_header_horiz_align": rng.choice(ALIGN_H), "default_header_vert_align": rng.choice(ALIGN_V),
                   "default_cell_horiz_align": rng.choice(ALIGN_H), "default_cell_vert_align": rng.choice(ALIGN_V)}
    tagger = rng.choice([None, None, _tag_by_length])
    return entries, columns, grid, options, tagger


def _check_cases():
    rng = random.Random(20261211)
    for index in range(CASES):
        entries, columns, grid, options, tagger = _case(rng)
        if options:
            formatter = _legacy.TableFormatter(columns, grid_style=grid, row_tagger=tagger, **options)
            expected = formatter.generate_table(entries)
            options = {**options, "use_attribs": False}  # TableFormatter's default; only generate_table() guesses
        else:
            expected = _legacy.generate_table(entries, columns, grid_style=grid, row_tagger=tagger)
        table = legacy_table(entries, columns, row_tagger=tagger, **options)
        actual = tf.BuiltinRenderer(grid=grid).render(table)
        if not table.columns:
            # No columns at all (no specs and no data): 0.1.x drew an empty frame, v2 draws nothing on purpose.
            assert actual == ""
            continue
        assert actual == expected, (f"case {index}: columns={columns!r} options={options!r} "
                                    f"grid={type(grid).__name__} tagger={tagger}\n--- 0.1.x\n{expected}\n--- v2\n{actual}")


def test_random_tables_match_0_1_x():
    _check_cases()


def test_random_tables_match_0_1_x_with_colorama():
    pytest.importorskip("colorama")
    try:
        tf.TableColors.set_color_library("colorama")
        _check_cases()
    finally:
        tf.TableColors.set_color_library("none")
