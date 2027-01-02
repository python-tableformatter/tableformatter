"""Differential parity check against the frozen 0.1.x implementation.

While the tests run, every tfmt.generate_table() call that gives columns is also drawn by 0.1.x (tests/legacy_0_1_x.py)
and must be identical. Calls without columns use the 1.0 guessing rules, which differ on purpose, and are not compared.
"""
import inspect
from collections.abc import Iterator

import oracle
import pytest

import tableformatter
from tableformatter import compat

_SIGNATURE = inspect.signature(compat.generate_table)


def _generate_table_both_ways(*args, **kwargs):
    bound = _SIGNATURE.bind(*args, **kwargs)
    bound.apply_defaults()
    arguments = bound.arguments
    if isinstance(arguments["rows"], Iterator):
        arguments["rows"] = list(arguments["rows"])  # a generator can be read only once
    actual = compat.generate_table(**arguments)
    if arguments["renderer"] is None and arguments["columns"]:
        expected = oracle.generate_table(arguments["rows"], arguments["columns"], arguments["grid_style"],
                                         arguments["transpose"], arguments["row_tagger"])
        assert actual == expected, f"1.0 output differs from 0.1.x:\n--- 0.1.x\n{expected}\n--- 1.0\n{actual}"
    return actual


@pytest.fixture(autouse=True)
def _parity_with_0_1_x(monkeypatch):
    monkeypatch.setattr(tableformatter, "generate_table", _generate_table_both_ways)
