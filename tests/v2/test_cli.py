"""The tfmt command: tableformatter.cli.main driven with in-memory streams."""
import io
import json
import os
import subprocess
import sys
import threading

import pytest
from wcwidth import wcswidth

import tableformatter as tfmt
from tableformatter import cli

FANCY = tfmt.FancyGrid()


def run(args, data=b"", **options):
    """(status, standard output, standard error) of one tfmt run."""
    if isinstance(data, str):
        data = data.encode()
    out, err = io.StringIO(), io.StringIO()
    status = cli.main(["-g", "fancy", *args], stdin=io.BytesIO(data), stdout=out, stderr=err, **options)
    return status, out.getvalue(), err.getvalue()


def table(rows, columns, **options):
    return tfmt.generate_table(rows, columns, grid_style=FANCY, **options)


def cells(out):
    """The text of every cell of a drawn fancy-grid table, row by row (header included)."""
    return [[cell.strip() for cell in line.strip("║").split("│")] for line in out.splitlines() if line.startswith("║")]


# ---------------------------------------------------------------- delimited text

def test_csv_from_standard_input_is_drawn_like_the_library_draws_it():
    status, out, err = run([], "name,city\nAnn,Oslo\nBob,Rome\n")
    assert (status, err) == (0, "")
    assert out == table([("Ann", "Oslo"), ("Bob", "Rome")], ["name", "city"])


def test_tsv():
    assert cells(run([], "a\tb\n1\tx y\n")[1]) == [["a", "b"], ["1", "x y"]]


def test_file_argument_and_dash(tmp_path):
    path = tmp_path / "data.csv"
    path.write_text("a,b\n1,2\n")
    assert cells(run([str(path)])[1]) == [["a", "b"], ["1", "2"]]
    assert cells(run(["-"], "a,b\n3,4\n")[1]) == [["a", "b"], ["3", "4"]]


def test_missing_file_is_a_usage_error(tmp_path):
    status, out, err = run([str(tmp_path / "absent.csv")])
    assert status == 2 and out == "" and err.startswith("tfmt: ") and "absent.csv" in err


def test_delimiter_option():
    assert cells(run(["-d", "|"], "a|b\n1|2\n")[1]) == [["a", "b"], ["1", "2"]]


def test_no_header_names_columns_by_position():
    assert cells(run(["--no-header"], "x,y\n1,2\n")[1]) == [["1", "2"], ["x", "y"], ["1", "2"]]


def test_ragged_rows_get_extra_columns_and_empty_cells():
    assert cells(run([], "a,b\n1\n1,2,3\n")[1]) == [["a", "b", "3"], ["1", "", ""], ["1", "2", "3"]]


def test_header_only_draws_an_empty_table():
    assert cells(run([], "a,b\n")[1]) == [["a", "b"]]


def test_empty_input_prints_nothing():
    assert run([], "") == (0, "", "")
    assert run([], "\n\n") == (0, "", "")


def test_crlf_bom_and_invalid_utf8():
    status, out, _ = run([], b"\xef\xbb\xbfa,b\r\n1,caf\xff\r\n")
    assert status == 0 and cells(out) == [["a", "b"], ["1", "caf\ufffd"]]


def test_quoted_field_spanning_lines():
    out = run([], 'a,b\n"one\ntwo",2\n')[1]
    assert cells(out) == [["a", "b"], ["one", "2"], ["two", ""]]


def test_text_stream_is_accepted_as_input():
    out = io.StringIO()
    assert cli.main(["-g", "fancy"], stdin=io.StringIO("a,b\n1,2\n"), stdout=out, stderr=io.StringIO()) == 0
    assert cells(out.getvalue()) == [["a", "b"], ["1", "2"]]


def test_version(capsys):
    with pytest.raises(SystemExit) as stop:
        cli.main(["--version"])
    assert stop.value.code == 0 and tfmt.__version__ in capsys.readouterr().out


def test_the_library_does_not_import_the_command():
    code = "import sys, tableformatter; print('tableformatter.cli' in sys.modules, 'argparse' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code], capture_output=True, text=True).stdout.split() == ["False", "False"]


def test_python_dash_m():
    done = subprocess.run([sys.executable, "-m", "tableformatter", "-g", "fancy"], input=b"a,b\n1,2\n", capture_output=True)
    assert done.returncode == 0 and cells(done.stdout.decode()) == [["a", "b"], ["1", "2"]]


# ---------------------------------------------------------------- JSON

def test_jsonl_objects_take_the_union_of_their_keys_in_first_seen_order():
    out = run([], '{"a": 1, "b": "x"}\n\n{"b": "y", "c": 3}\n')[1]
    assert cells(out) == [["a", "b", "c"], ["1", "x", ""], ["", "y", "3"]]


def test_jsonl_arrays_and_plain_values():
    assert cells(run([], '[1, "x"]\n[2, "y"]\n')[1]) == [["1", "2"], ["1", "x"], ["2", "y"]]
    assert cells(run(["-f", "jsonl"], '"one"\n42\n')[1]) == [["value"], ["one"], ["42"]]


def test_json_values_keep_json_spelling():
    out = run([], '{"t": true, "f": false, "n": null, "e": 1e3, "big": 1.50, "o": {"k": [1, null, "s"]}}\n{"t": 1}\n')[1]
    assert cells(out)[1] == ["true", "false", "", "1e3", "1.50", '{"k": [1, null, "s"]}']


def test_flatten():
    out = run(["--flatten"], '{"id": 1, "addr": {"city": "Oslo", "geo": {"lat": 59.9}}, "tags": [1, 2]}\n{"id": 2}\n')[1]
    assert cells(out)[:2] == [["id", "addr.city", "addr.geo.lat", "tags"], ["1", "Oslo", "59.9", "[1, 2]"]]


def test_flatten_leaves_no_column_for_an_object_that_is_null_in_some_records():
    out = run(["--flatten"], '{"id": 1, "req": {"ms": 5}}\n{"id": 2, "req": null}\n{"id": 3, "req": "text"}\n')[1]
    assert cells(out) == [["id", "req.ms", "req"], ["1", "5", ""], ["2", "", ""], ["3", "", "text"]]
    out = run(["--flatten"], '{"id": 1, "req": {"ms": 5}}\n{"id": 2, "req": null}\n')[1]
    assert cells(out) == [["id", "req.ms"], ["1", "5"], ["2", ""]]


def test_nested_draws_a_table_in_the_cell_and_deeper_values_as_json():
    data = '{"id": 1, "addr": {"city": "Oslo", "geo": {"lat": 59.9}}}\n{"id": 2, "addr": {"city": "Rome"}}\n'
    one = run(["--nested"], data)[1]
    assert "city" in one and '{"lat": 59.9}' in one and "{'" not in one
    two = run(["--depth", "2"], data)[1]
    assert '{"lat"' not in two and "lat" in two and "59.9" in two


def test_json_document_array_of_objects():
    out = run([], '[\n  {"a": 1, "b": true},\n  {"a": 2, "b": null}\n]\n')[1]
    assert cells(out) == [["a", "b"], ["1", "true"], ["2", ""]]
    assert cells(run([], '[{"a": 1}, {"a": 2}]\n')[1]) == [["a"], ["1"], ["2"]]


def test_json_document_of_another_shape_uses_the_librarys_guess():
    out = run([], '{\n "name": ["Ann", "Bob"],\n "age": [31, 27]\n}\n')[1]
    assert cells(out) == [["name", "age"], ["Ann", "31"], ["Bob", "27"]]


def test_a_single_object_is_drawn_as_fields_and_values():
    out = run([], '{"name": "x", "ok": true, "tags": ["a", "b"]}\n')[1]
    assert [line.strip("║").split("║") for line in out.splitlines() if line.startswith("║")] == [
        [" name ", " x          "], [" ok   ", " true       "], [" tags ", ' ["a", "b"] ']]
    assert out.endswith("╝\n")


def test_bad_json_line_draws_the_rows_before_it_and_fails():
    status, out, err = run([], '{"a": 1}\n{"a": 2}\nnot json\n{"a": 3}\n')
    assert status == 1 and cells(out) == [["a"], ["1"], ["2"]] and out.rstrip().endswith("╝")
    assert err.startswith("tfmt: line 3: ") and "--skip-invalid" in err


def test_bad_json_document():
    status, out, err = run([], '[\n{"a": 1},\n')
    assert status == 1 and out == "" and err.startswith("tfmt: ")


def test_skip_invalid_reports_a_count():
    status, out, err = run(["--skip-invalid"], '{"a": 1}\nnot json\nnor this\n{"a": 3}\n')
    assert status == 0 and cells(out) == [["a"], ["1"], ["3"]]
    assert err == "tfmt: skipped 2 lines that could not be read\n"


# ---------------------------------------------------------------- aligned text

KUBECTL = """\
NAME                     READY   STATUS    RESTARTS   LAST SEEN
web-5d4f8c7b9-abcde      1/1     Running   0          5m ago
worker-7c9d8b6f5-xyz12   0/1     Pending   12         2h ago
"""

PS = """\
    PID TTY          TIME CMD
   1234 pts/0    00:00:01 bash
  98765 pts/12   00:01:10 sleep 100
"""

DF = """\
Filesystem      Size  Used Avail Use% Mounted on
/dev/sda1       100G   40G   60G  40% /
tmpfs           7.8G     0  7.8G   0% /dev/shm
"""


def test_aligned_text_with_wide_gaps():
    assert cells(run([], KUBECTL)[1]) == [
        ["NAME", "READY", "STATUS", "RESTARTS", "LAST SEEN"],
        ["web-5d4f8c7b9-abcde", "1/1", "Running", "0", "5m ago"],
        ["worker-7c9d8b6f5-xyz12", "0/1", "Pending", "12", "2h ago"]]


def test_aligned_text_with_right_aligned_columns_and_one_space_headers():
    assert cells(run([], PS)[1]) == [["PID", "TTY", "TIME", "CMD"], ["1234", "pts/0", "00:00:01", "bash"],
                                     ["98765", "pts/12", "00:01:10", "sleep 100"]]


def test_aligned_text_joins_a_header_word_that_has_no_values():
    assert cells(run([], DF)[1]) == [["Filesystem", "Size", "Used", "Avail", "Use%", "Mounted on"],
                                     ["/dev/sda1", "100G", "40G", "60G", "40%", "/"],
                                     ["tmpfs", "7.8G", "0", "7.8G", "0%", "/dev/shm"]]


def test_aligned_text_row_after_the_batch_that_overruns_its_column():
    text = "NAME   STATE\nab     up\na-very-long-name down\n"
    later = cells(run(["--sample", "1"], text)[1])[2:]  # the long name wraps in its narrow column
    assert "".join(row[0] for row in later) == "a-very-long-name" and "".join(row[1] for row in later) == "down"


def test_aligned_text_without_a_header():
    assert cells(run(["--no-header"], "ab   1\ncd  22\n")[1]) == [["1", "2"], ["ab", "1"], ["cd", "22"]]


def test_words_format():
    assert cells(run(["-f", "words"], "a b   c\n1  2 3\n")[1]) == [["a", "b", "c"], ["1", "2", "3"]]


# ---------------------------------------------------------------- detection

@pytest.mark.parametrize("first, expected", [
    ('{"a": 1}', "jsonl"), ("{", "json"), ('{"a": [', "json"),
    ("[1, 2]", "jsonl"), ('[{"a": 1}]', "json"), ("[", "json"), ("[[1, 2], [3, 4]]", "json"),
    ("a\tb", "tsv"), ("a,b", "csv"), ("a;b", "csv"), ("NAME   AGE, YEARS", "columns"), ("NAME AGE", "columns"),
])
def test_detection(first, expected):
    assert cli.detect(first)[0] == expected


def test_detection_of_semicolons_and_forcing_a_format():
    assert cells(run([], "a;b\n1;2\n")[1]) == [["a", "b"], ["1", "2"]]
    assert cells(run([], "a,b;c\n1,2;3\n")[1]) == [["a", "b;c"], ["1", "2;3"]]
    assert cells(run(["-f", "columns"], "a,b  c\n1,2  3\n")[1]) == [["a,b", "c"], ["1,2", "3"]]


# ---------------------------------------------------------------- output options

def test_columns_option_selects_and_orders():
    assert cells(run(["-c", "b,a"], "a,b,c\n1,2,3\n")[1]) == [["b", "a"], ["2", "1"]]
    assert cells(run(["-c", "b,zz"], '{"a": 1, "b": 2}\n{"a": 1}\n')[1]) == [["b", "zz"], ["2", ""], ["", ""]]


def test_unknown_column_in_a_header_format_is_a_usage_error():
    status, out, err = run(["-c", "a,nope"], "a,b\n1,2\n")
    assert status == 2 and out == "" and "nope" in err and "a, b" in err


@pytest.mark.parametrize("name, grid", [("fancy", tfmt.FancyGrid), ("alternating", tfmt.AlternatingRowGrid),
                                        ("sparse", tfmt.SparseGrid), ("inner", tfmt.InnerGrid)])
def test_grid_option(name, grid):
    out = io.StringIO()
    args = ["-g", name, "--color", "never"]
    assert cli.main(args, stdin=io.BytesIO(b"a,b\n1,2\n3,4\n"), stdout=out, stderr=io.StringIO()) == 0
    renderer = tfmt.BuiltinRenderer(grid=grid(), palette="none")
    expected = tfmt.ingest([("1", "2"), ("3", "4")], columns=["a", "b"]).render(renderer)
    assert out.getvalue() == expected


def test_width_option_and_default():
    text = "a,b\n" + "word " * 30 + ",x\n"
    assert max(wcswidth(line) for line in run([], text)[1].splitlines()) > 150  # not a terminal: no limit
    assert max(wcswidth(line) for line in run(["-w", "40"], text)[1].splitlines()) == 40
    assert run(["-w", "0"], text)[1] == run([], text)[1]


def test_width_defaults_to_the_terminal_when_output_is_one(monkeypatch):
    class Terminal(io.StringIO):
        def isatty(self):
            return True
    monkeypatch.setenv("COLUMNS", "30")
    out = Terminal()
    cli.main(["-g", "fancy", "--color", "never"], stdin=io.BytesIO(b"a,b\n" + b"word " * 30 + b",x\n"), stdout=out,
             stderr=io.StringIO())
    assert max(wcswidth(line) for line in out.getvalue().splitlines()) == 30


def test_max_col_width_and_wrap_modes():
    text = "a\nabcdefghijklmnopqrstuvwxyz\n"
    assert cells(run(["--max-col-width", "10"], text)[1])[1:] == [["abcdefghij"], ["klmnopqrst"], ["uvwxyz"]]
    assert cells(run(["--max-col-width", "10", "--wrap", "truncate"], text)[1])[1:] == [["abcdefghi…"]]
    assert cells(run(["--max-col-width", "10", "--wrap", "truncate-front"], text)[1])[1:] == [["…rstuvwxyz"]]
    assert cells(run(["--max-col-width", "11", "--wrap", "truncate-middle"], text)[1])[1:] == [["abcd … wxyz"]]


def test_hide_header():
    assert cells(run(["--hide-header"], "a,b\n1,2\n")[1]) == [["1", "2"]]


def test_color_option():
    args, data = ["-g", "alternating"], b"a\n1\n2\n3\n"
    def drawn(*extra, stream=io.StringIO):
        out = stream()
        cli.main([*args, *extra], stdin=io.BytesIO(data), stdout=out, stderr=io.StringIO())
        return out.getvalue()

    class Terminal(io.StringIO):
        def isatty(self):
            return True
    assert "\x1b[" in drawn("--color", "always")
    assert "\x1b[" not in drawn("--color", "never", stream=Terminal)
    assert "\x1b[" not in drawn() and "\x1b[" in drawn(stream=Terminal)


def test_numeric_columns_are_right_aligned_and_untouched():
    out = run([], "name,n,mixed\na,1,5\nbb,\nccc,\"1,234.50\",x\n")[1]
    assert out.splitlines()[1] == "║ name │        n │ mixed ║"
    assert out.splitlines()[3:8:2] == ["║ a    │     1    │ 5     ║", "║ bb   │          │       ║",
                                       "║ ccc  │ 1,234.50 │ x     ║"]
    assert run([], '{"n": 1.50}\n{"n": -2e3}\n')[1].splitlines()[3:6:2] == ["║ 1.50 ║", "║ -2e3 ║"]


def test_transpose():
    out = run(["--transpose"], "name,age\nAnn,31\nBob,27\n")[1]
    assert [line for line in out.splitlines() if line.startswith("║")] == ["║ name ║ Ann │ Bob ║", "║  age ║ 31  │ 27  ║"]


def test_bad_option_value_is_a_usage_error(capsys):
    with pytest.raises(SystemExit) as stop:
        cli.main(["--sample", "0"], stdin=io.BytesIO(b""))
    assert stop.value.code == 2


# ---------------------------------------------------------------- the first batch, streaming, endings

class Live:
    """A standard input that hands out a line only when the test says so."""

    def __init__(self):
        self._lines, self._ready = [], threading.Semaphore(0)

    def send(self, line):
        self._lines.append(line)
        self._ready.release()

    def readline(self):
        self._ready.acquire()
        line = self._lines.pop(0)
        if isinstance(line, BaseException):
            raise line
        return line


class Watched(io.StringIO):
    """Standard output that lets a test wait until some text has been written."""

    def __init__(self):
        super().__init__()
        self._changed = threading.Condition()

    def write(self, text):
        with self._changed:
            written = super().write(text)
            self._changed.notify_all()
        return written

    def wait_for(self, text):
        with self._changed:
            assert self._changed.wait_for(lambda: text in self.getvalue(), timeout=5), self.getvalue()


def live(args, **options):
    source, out, err, result = Live(), Watched(), io.StringIO(), {}
    def work():
        result["status"] = cli.main(["-g", "fancy", *args], stdin=source, stdout=out, stderr=err, quiet=0.05, **options)
    thread = threading.Thread(target=work, daemon=True)  # a run that hangs must not hang the tests
    thread.start()
    def finish():
        thread.join(timeout=5)
        assert not thread.is_alive()
        return result["status"], out.getvalue(), err.getvalue()
    return source, out, finish


def test_a_quiet_stream_is_drawn_before_it_ends_and_later_rows_one_at_a_time():
    source, out, finish = live([])
    source.send(b'{"a": "first"}\n')
    out.wait_for("first")
    assert "╝" not in out.getvalue()
    source.send(b'{"a": "next"}\n')
    out.wait_for("next")
    assert "╝" not in out.getvalue()
    source.send(b"")
    status, text, err = finish()
    assert (status, err) == (0, "") and cells(text) == [["a"], ["first"], ["next"]] and text.rstrip().endswith("╝")


def test_a_header_alone_is_not_drawn_until_a_row_or_the_end_arrives():
    source, out, finish = live([])
    source.send(b"name,city\n")
    threading.Event().wait(0.2)
    assert out.getvalue() == ""
    source.send(b"Ann,Oslo\n")
    out.wait_for("Oslo")
    source.send(b"")
    assert finish()[0] == 0


def test_sample_caps_the_batch_and_all_waits_for_the_end():
    text = "a\nx\nwider\n"
    assert cells(run(["--sample", "1"], text)[1])[1:] == [["x"], ["w"], ["i"], ["d"], ["e"], ["r"]]
    assert cells(run([], text)[1])[1:] == [["x"], ["wider"]]
    source, out, finish = live(["--all"])
    source.send(b"a\n")
    source.send(b"x\n")
    threading.Event().wait(0.2)
    assert out.getvalue() == ""
    source.send(b"wider\n")
    source.send(b"")
    assert cells(finish()[1])[1:] == [["x"], ["wider"]]


def test_a_live_stream_shares_the_spare_width_among_its_columns():
    source, out, finish = live(["-w", "40"])
    source.send(b'{"a": "x", "b": "y"}\n')
    out.wait_for("y")
    source.send(b'{"a": "fifteen letters", "b": "more text here"}\n')
    source.send(b"")
    text = finish()[1]
    assert cells(text)[2] == ["fifteen letters", "more text here"]
    assert {wcswidth(line) for line in text.splitlines()} == {39}


def test_a_field_first_seen_after_the_batch_is_reported():
    status, out, err = run(["--sample", "1"], '{"a": 1}\n{"a": 2, "zz": 5}\n{"a": 3, "zz": 6, "y": 0}\n')
    assert status == 0 and cells(out) == [["a"], ["1"], ["2"], ["3"]]
    assert err == "tfmt: 2 rows had fields that are not shown: zz, y (name columns with -c, or raise --sample)\n"
    assert run(["--sample", "1", "-c", "a"], '{"a": 1}\n{"a": 2, "zz": 5}\n')[2] == ""
    assert run(["--sample", "1"], '{"a": 1}\n{"a": 2, "zz": null}\n')[2] == ""  # null: nothing is lost


def test_an_interrupt_closes_the_table():
    source, out, finish = live([])
    source.send(b'{"a": "first"}\n')
    out.wait_for("first")
    source.send(KeyboardInterrupt())
    status, text, err = finish()
    assert status == 130 and text.rstrip().endswith("╝") and err == ""


def test_a_closed_output_pipe_ends_quietly():
    class Closed(io.StringIO):
        def write(self, text):
            raise BrokenPipeError
    err = io.StringIO()
    assert cli.main([], stdin=io.BytesIO(b"a\n1\n"), stdout=Closed(), stderr=err) == 0 and err.getvalue() == ""


def test_output_that_cannot_encode_the_grid_replaces_characters():
    raw = io.BytesIO()
    out = io.TextIOWrapper(raw, encoding="ascii", errors="strict")
    assert cli.main(["-g", "fancy"], stdin=io.BytesIO(b"a\n1\n"), stdout=out, stderr=io.StringIO()) == 0
    out.flush()
    assert b" a " in raw.getvalue() and b" 1 " in raw.getvalue() and b"?" in raw.getvalue()


def test_json_round_trip_of_compact_text():
    out = run([], '{"o": {"k": [1.0, true, null, "s\\"q"]}}\n{"o": 1}\n')[1]
    assert json.loads(cells(out)[1][0]) == {"k": [1.0, True, None, 's"q']}


# ---------------------------------------------------------------- found by review

def process(args, lines, close=False):
    """Run the real command, feed it lines, and leave its input open (unless close) as a live producer would."""
    child = subprocess.Popen([sys.executable, "-m", "tableformatter", "-g", "fancy", *args], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        child.stdin.write(lines)
        child.stdin.flush()
        if close:
            child.stdin.close()
        child.wait(timeout=20)
        return child.returncode, child.stdout.read().decode(), child.stderr.read().decode()
    finally:
        child.kill()
        for pipe in (child.stdin, child.stdout, child.stderr):
            pipe.close()


def test_the_process_exits_cleanly_while_its_input_is_still_open():
    status, out, err = process([], b'{"a": 1}\noops\n')
    assert status == 1 and err.startswith("tfmt: line 2: ") and "Fatal" not in err and out.rstrip().endswith("╝")
    status, _, err = process(["-c", "zz"], b"a,b\n1,2\n")
    assert status == 2 and "Fatal" not in err


def test_a_bad_first_line_is_reported():
    status, out, err = run(["-f", "jsonl"], '{"a": 1\n{"a": 2}\n')
    assert (status, out) == (1, "") and err.startswith("tfmt: line 1: ")


def test_repeated_header_names_keep_their_own_values():
    assert cells(run([], "a,a,b\n1,2,3\n")[1]) == [["a", "a", "b"], ["1", "2", "3"]]
    assert cells(run([], "a,,,b\n1,2,3,4\n")[1]) == [["a", "", "", "b"], ["1", "2", "3", "4"]]


def test_a_blank_line_at_the_end_of_the_batch_does_not_hold_rows_back():
    source, out, finish = live([])
    source.send(b'{"a": "first"}\n')
    source.send(b"\n")
    out.wait_for("first")
    source.send(b"")
    assert finish()[0] == 0


def test_an_interrupt_before_the_first_rows_are_drawn_still_draws_them():
    source, _, finish = live(["--all"])
    source.send(b'{"a": "first"}\n')
    source.send(b'{"a": "second"}\n')
    source.send(KeyboardInterrupt())
    status, text, _ = finish()
    assert status == 130 and cells(text) == [["a"], ["first"], ["second"]] and text.rstrip().endswith("╝")
    source, _, finish = live(["--all"])
    source.send(b'{"a": "only"}\n')
    source.send(KeyboardInterrupt())
    status, text, _ = finish()
    assert status == 130 and cells(text) == [["a"], ["only"]]


def test_nested_arrays_keep_json_spelling():
    out = run(["-f", "jsonl", "--nested"], '{"a": 1, "b": [1, true, null, 1e3]}\n')[1]
    assert "[1, true, null, 1e3]" in out
    out = run(["-f", "jsonl", "--nested"], '{"a": 1, "b": [{"x": 1, "y": true}, {"x": 2, "y": null}]}\n')[1]
    assert "true" in out and "['" not in out and '{"x"' not in out and "x" in out
    out = run(["--nested"], '{"name": "n", "tags": ["a", "b"]}\n')[1]
    assert '["a", "b"]' in out


PS_AUX = """\
USER         PID %CPU %MEM    VSZ   RSS TTY      STAT START   TIME COMMAND
root           1  0.0  0.1  22000 13000 ?        Ss   Dec30   0:05 /sbin/init splash
ann         1551  1.2  0.5 2992756 79308 ?       Sl   Dec30  38:25 uvicorn app:main --port 80
ann         1600  0.0  0.0   7000  3000 pts/0    S    10:00   0:00 bash
ann         1601  0.3  0.9 11186516 150968 ?     Sl   10:00   0:00 node server.js
ann         1611  0.3  0.9 1186516 50968 ?       Sl   10:00   0:00 node
ann         1612  0.3  0.9 1186516 50968 ?       Sl   10:00   0:00 node
ann         1602  0.0  0.0   7000  3000 pts/0    S    10:00   0:00 bash
ann         1603  0.0  0.0   7000  3000 pts/0    S    10:00   0:00 bash
ann         1604  0.0  0.0   7000  3000 pts/0    S    10:00   0:00 bash
ann         1605  0.0  0.0   7000  3000 pts/0    S    10:00   0:00 bash
ann         1606  0.0  0.0   7000  3000 pts/0    S    10:00   0:00 bash
ann         1607  0.0  0.0   7000  3000 pts/0    S    10:00   0:00 bash
ann         1608  0.0  0.0   7000  3000 pts/0    S    10:00   0:00 sleep 100
"""


def test_aligned_text_tolerates_a_few_values_that_overrun_their_column():
    rows = cells(run([], PS_AUX)[1])
    assert rows[0] == ["USER", "PID", "%CPU", "%MEM", "VSZ", "RSS", "TTY", "STAT", "START", "TIME", "COMMAND"]
    assert rows[2] == ["ann", "1551", "1.2", "0.5", "2992756", "79308", "?", "Sl", "Dec30", "38:25",
                       "uvicorn app:main --port 80"]
    assert rows[-1][-1] == "sleep 100"


def test_a_later_right_aligned_value_that_overruns_stays_under_its_header():
    text = "NAME   PID  RSS CMD\nfoo     12  100 sh\nbar      7   90 ls\nbaz  12345 99999 vim\n"
    later = cells(run(["--sample", "2"], text)[1])[3:]  # the long numbers wrap in their narrow columns
    assert ["".join(row[index] for row in later) for index in range(4)] == ["baz", "12345", "99999", "vim"]


def test_delimiter_must_be_one_character_and_tab_can_be_written_out(capsys):
    assert cells(run(["-d", "\\t"], "a\tb\n1\t2\n")[1]) == [["a", "b"], ["1", "2"]]
    with pytest.raises(SystemExit) as stop:
        cli.main(["-d", "ab"], stdin=io.BytesIO(b""))
    assert stop.value.code == 2 and "one character" in capsys.readouterr().err


def test_nested_reads_everything_so_later_nested_tables_fit():
    text = '{"a": 1, "b": {"c": 2}}\n{"a": 2, "b": {"c": 3, "dddddddd": "long value here"}}\n'
    out = run(["--nested", "--sample", "1"], text)[1]
    assert len({wcswidth(line) for line in out.splitlines()}) == 1


def test_a_very_long_csv_field_is_read():
    assert run([], "a,b\n" + "x" * 200_000 + ",1\n")[0] == 0


def test_spare_width_is_only_shared_for_a_live_stream_and_respects_the_column_limit():
    text = "a,b\n" + "1,2\n" * 5
    assert run(["-w", "60", "--sample", "2"], text)[1] == run(["--sample", "2"], text)[1]
    source, out, finish = live(["-w", "60", "--max-col-width", "5"])
    source.send(b'{"a": "abc", "b": 1}\n')
    out.wait_for("abc")
    source.send(b"")
    assert max(wcswidth(line) for line in finish()[1].splitlines()) <= 2 * 5 + 7


def test_unknown_column_with_no_header_and_late_trailing_empty_values():
    assert run(["--no-header", "-c", "1,zz"], "1,2\n3,4\n")[0] == 2
    assert run(["--sample", "1"], "a,b\n1,2\n6,7,\n")[2] == ""


def test_columns_option_selects_fields_of_a_single_object():
    out = run(["-c", "b,a"], '{"a": 1, "b": "x", "c": 3}\n')[1]
    assert [line[2] for line in out.splitlines() if line.startswith("║")] == ["b", "a"]


def test_a_bracketed_log_line_is_not_taken_for_a_json_document():
    assert cli.detect("[INFO] started the server")[0] == "columns"
    assert cli.detect('[{"a": 1},')[0] == "json"


def test_concatenated_json_documents_are_records():
    assert cells(run([], '{\n  "a": 1\n}\n{\n  "a": 2\n}\n')[1]) == [["a"], ["1"], ["2"]]


def test_aligned_text_is_cut_by_display_column_not_character_count():
    text = "NAME      STATUS   AGE\n日本語テ  Running  5d\ncafe\u0301      Pending  2h\n"
    assert cells(run([], text)[1]) == [["NAME", "STATUS", "AGE"], ["日本語テ", "Running", "5d"],
                                       ["cafe\u0301", "Pending", "2h"]]
    later = cells(run(["--sample", "1", "-f", "columns"], "NAME      STATE\nab        up\n日本語テスト  down\n")[1])[2:]
    assert "".join(row[0] for row in later) == "日本語テスト" and "".join(row[1] for row in later) == "down"


def test_piped_output_is_utf8_whatever_the_locale_says():
    done = subprocess.run([sys.executable, "-m", "tableformatter", "-g", "fancy"], input=b"a\n1\n", capture_output=True,
                          env={**os.environ, "PYTHONIOENCODING": "ascii", "PYTHONUTF8": "0"})
    assert done.returncode == 0 and cells(done.stdout.decode("utf-8")) == [["a"], ["1"]]


def test_a_first_line_that_does_not_line_up_with_the_rest_is_not_a_header():
    text = ("total 12\n-rw-r--r-- 1 ann staff  7875 Jan  1 20:12 CHANGELOG.md\n"
            "drwxr-xr-x 3 ann staff  4096 Dec  8 20:12 docs\n")
    rows = cells(run([], text)[1])
    assert rows[0] == ["1", "2", "3", "4", "5", "6", "7", "8", "9"] and rows[1][0] == "total 12"
    assert rows[2] == ["-rw-r--r--", "1", "ann", "staff", "7875", "Jan", "1", "20:12", "CHANGELOG.md"]
    assert cells(run([], "NAME\nalpha\nbeta\n")[1]) == [["NAME"], ["alpha"], ["beta"]]  # one real column keeps its header


TOP = """\
top - 21:23:35 up 11 days,  4:27,  0 user,  load average: 0.11, 0.19, 0.19
Tasks: 167 total,   1 running, 166 sleeping,   0 stopped,   0 zombie

    PID USER      PR  NI    VIRT    RES S  %CPU COMMAND
    657 root      20   0 2992756  75384 S  18.2 containerd
    734 root      20   0 5292500 109248 S   9.1 dockerd
     12 ann       20   0    7000   3000 S   0.0 bash
"""


def test_skip_ignores_leading_lines():
    assert cells(run(["--skip", "2"], TOP)[1]) == [
        ["PID", "USER", "PR", "NI", "VIRT", "RES", "S", "%CPU", "COMMAND"],
        ["657", "root", "20", "0", "2992756", "75384", "S", "18.2", "containerd"],
        ["734", "root", "20", "0", "5292500", "109248", "S", "9.1", "dockerd"],
        ["12", "ann", "20", "0", "7000", "3000", "S", "0.0", "bash"]]
    assert cells(run(["--skip", "1"], "junk\na,b\n1,2\n")[1]) == [["a", "b"], ["1", "2"]]
    assert run(["--skip", "5"], "a,b\n1,2\n") == (0, "", "")
    assert run(["--skip", "1"], 'junk\n{"a": 1}\nbad\n')[2].startswith("tfmt: line 3: ")


def test_separator_lines_are_not_rows():
    text = "Package   Version\n--------- -------\nattrs     26.1.0\nwcwidth   0.2.13\n"
    assert cells(run([], text)[1]) == [["Package", "Version"], ["attrs", "26.1.0"], ["wcwidth", "0.2.13"]]
    text = "Name      Version\n+++-=====-=======\nadduser   3.137\n=================\n"
    assert cells(run([], text)[1]) == [["Name", "Version"], ["adduser", "3.137"]]
    assert cells(run(["-f", "words"], "a b\n--- ---\n1 2\n")[1]) == [["a", "b"], ["1", "2"]]
    assert cells(run([], "a,b\n-,--\n")[1]) == [["a", "b"], ["-", "--"]]  # delimited text means what it says


def test_an_object_that_only_wraps_an_array_of_records_is_unwrapped():
    pretty = '{\n  "blockdevices": [\n    {"name": "sda", "ro": true},\n    {"name": "sdb", "ro": false}\n  ]\n}\n'
    assert cells(run([], pretty)[1]) == [["name", "ro"], ["sda", "true"], ["sdb", "false"]]
    assert cells(run([], '{"items": [{"id": 1}, {"id": 2}]}\n')[1]) == [["id"], ["1"], ["2"]]
    assert cells(run([], '{"items": [1, 2]}\n')[1]) == [["items"], ["1"], ["2"]]  # a column of plain values
    assert "total" in run([], '{"items": [{"id": 1}], "total": 1}\n')[1]


def test_a_rule_under_the_header_defines_the_columns():
    text = ("Package   Version Editable project location\n--------- ------- -------------------------\n"
            "attrs     26.1.0\nmy pkg    1.0     /home/ann/src/my pkg\n")
    assert cells(run([], text)[1]) == [["Package", "Version", "Editable project location"], ["attrs", "26.1.0", ""],
                                       ["my pkg", "1.0", "/home/ann/src/my pkg"]]
