import dataclasses
import subprocess
import sys

import pytest

import tableformatter as tf

rich = pytest.importorskip("rich")

from rich.console import Console  # noqa: E402
from rich.table import Table as RichTable  # noqa: E402

from tableformatter.render.rich import RichRenderer, to_rich  # noqa: E402


def test_render_returns_plain_text_with_headers_and_values():
    out = tf.ingest([{"name": "Ann", "n": 1}, {"name": "Bo", "n": 22}]).render(RichRenderer())
    assert "name" in out and "Ann" in out and "22" in out and "\x1b" not in out


def test_to_rich_gives_a_rich_table_for_your_own_console():
    table = to_rich(tf.ingest([(1, 2)], columns=["A", "B"]), title="Mine")
    assert isinstance(table, RichTable) and [c.header.plain for c in table.columns] == ["A", "B"]
    console = Console(record=True, width=40)
    console.print(table)
    assert "Mine" in console.export_text()


def test_lazy_names_on_the_package():
    assert tf.RichRenderer is RichRenderer and tf.to_rich is to_rich


def test_alignment_width_and_truncation_carry_over():
    columns = [tf.Column("L"), tf.Column("R", cell_halign=tf.ColumnAlignment.AlignRight),
               tf.Column("T", width=6, wrap_mode=tf.WrapMode.TRUNCATE_END), tf.Column("W", width=6)]
    drawn = to_rich(tf.ingest([("a", "b", "truncated text", "wrapped text")], columns=columns))
    assert [c.justify for c in drawn.columns] == ["left", "right", "left", "left"]
    assert drawn.columns[2].max_width == 6 and drawn.columns[2].no_wrap and drawn.columns[2].overflow == "ellipsis"
    assert not drawn.columns[3].no_wrap
    out = tf.ingest([("a", "b", "truncated text", "wrapped text")], columns=columns).render(RichRenderer())
    assert "trunc…" in out and "wrappe" in out


def test_ansi_text_becomes_styles():
    table = tf.ingest([tf.Row("plain", "\x1b[31mred\x1b[0m", text_color="\x1b[32m")], columns=["A", "B"])
    plain = table.render(RichRenderer())
    assert "\x1b" not in plain and "[31m" not in plain and "red" in plain
    coloured = table.render(RichRenderer(color=True))
    assert "\x1b[32m" in coloured and "\x1b[31m" in coloured
    assert len(plain.splitlines()[3]) == len(plain.splitlines()[1])  # widths ignore the escape codes


def test_hidden_header_row_header_and_transpose():
    assert "A" not in tf.ingest([("x", "y")]).render(RichRenderer())
    out = tf.ingest([("x", "y")], columns=["A", "B"]).transpose().render(RichRenderer())
    assert out.count("A") == 1 and "x" in out


def test_nested_tables_and_formatters():
    @dataclasses.dataclass
    class Inner:
        size: int

    table = tf.ingest([{"name": "n", "inner": Inner(2048)}])
    table.nesting_depth = 1
    table.formatters[int] = tf.FormatBytes()
    out = table.render(RichRenderer())
    assert "size" in out and "2.00 KB" in out


def test_rich_protocol_values_are_handed_to_rich_unless_formatted():
    class Fancy:
        def __rich__(self):
            return "[bold]fancy[/bold]"

        def __str__(self):
            return "plain-str"

    table = tf.ingest([(Fancy(),)], columns=["V"])
    assert "fancy" in table.render(RichRenderer()) and "plain-str" not in table.render(RichRenderer())
    assert "plain-str" in table.render()  # the built-in renderer uses str()
    table.formatters[Fancy] = lambda value: "formatted"
    assert "formatted" in table.render(RichRenderer())


def test_width_and_box_options():
    import rich.box

    table = tf.ingest([("a long value " * 6, "b")], columns=["A", "B"])
    out = table.render(RichRenderer(width=40, box=rich.box.ASCII))
    assert max(len(line) for line in out.splitlines()) <= 40 and "+" in out
    table.max_table_width = 30
    assert max(len(line) for line in table.render(RichRenderer()).splitlines()) <= 30


def test_generate_table_with_rich_renderer():
    from tableformatter import compat

    assert "Ann" in compat.generate_table([("Ann", 1)], ["Name", "N"], renderer=RichRenderer())
    assert tf.ingest([]).render(RichRenderer()) == ""


def test_importing_tableformatter_does_not_import_rich():
    code = "import sys, tableformatter as tf; tf.ingest([(1,)]).render(); print('rich' in sys.modules)"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout
    assert out.strip() == "False"
