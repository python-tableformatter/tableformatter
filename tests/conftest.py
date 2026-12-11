"""Differential parity check for slices 3-4.

While the tests run, every tf.generate_table() call also builds the table through the v2 core
(compat.legacy_table + BuiltinRenderer) and asserts the result is identical to 0.1.x. Transposed tables are
skipped until slice 4. Removed in slice 5, when generate_table itself runs on the v2 core.
"""
import inspect
from collections.abc import Iterator

import pytest

import tableformatter
from tableformatter import _legacy
from tableformatter.compat import legacy_table
from tableformatter.render.builtin import BuiltinRenderer

_SIGNATURE = inspect.signature(_legacy.generate_table)


def _generate_table_both_ways(*args, **kwargs):
    bound = _SIGNATURE.bind(*args, **kwargs)
    bound.apply_defaults()
    arguments = bound.arguments
    if isinstance(arguments["rows"], Iterator):
        arguments["rows"] = list(arguments["rows"])  # a generator can be read only once
    expected = _legacy.generate_table(**arguments)
    if not arguments["transpose"]:
        table = legacy_table(arguments["rows"], arguments["columns"], row_tagger=arguments["row_tagger"])
        actual = BuiltinRenderer(grid=arguments["grid_style"]).render(table)
        assert actual == expected, f"v2 output differs from 0.1.x:\n--- 0.1.x\n{expected}\n--- v2\n{actual}"
    return expected


@pytest.fixture(autouse=True)
def _v2_parity(monkeypatch):
    monkeypatch.setattr(tableformatter, "generate_table", _generate_table_both_ways)
