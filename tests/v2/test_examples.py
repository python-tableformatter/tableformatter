"""Every example program runs, without a terminal, and prints what its saved output says."""
import importlib.util
import pathlib

import pytest

EXAMPLES = pathlib.Path(__file__).parents[2] / "examples"
spec = importlib.util.spec_from_file_location("run_all", EXAMPLES / "run_all.py")
run_all = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_all)

pytest.importorskip("rich")
pytest.importorskip("pandas")
pytest.importorskip("pydantic")
pytest.importorskip("attr")
pytest.importorskip("colorama")


def test_there_are_examples():
    assert len(run_all.examples()) >= 12


@pytest.mark.parametrize("path", run_all.examples(), ids=lambda path: path.stem)
def test_examples_run(path):
    saved = run_all.OUTPUT / (path.stem + ".txt")
    assert saved.exists(), "run `python examples/run_all.py` to save this example's output"
    assert run_all.run(path) == saved.read_text(encoding="utf-8")


@pytest.mark.parametrize("path", sorted((EXAMPLES / "legacy_api").glob("*.py")), ids=lambda path: path.stem)
def test_legacy_examples_still_run(path, tmp_path):
    if path.stem == "cmd2_tables":
        pytest.importorskip("cmd2")
    run_all.run(path, cwd=tmp_path)  # one of them writes files to the current directory
