#!/usr/bin/env python
"""Run every example and save what it prints under examples/output/.

    python examples/run_all.py            # rewrite the saved outputs
    python examples/run_all.py --check    # compare with the saved outputs instead (exit 1 on a difference)

The saved files contain colour escape sequences where an example uses colour: view them with `cat` or
`less -R` in a terminal.
"""
import os
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).parent
OUTPUT = HERE / "output"


def examples():
    return sorted(path for path in HERE.glob("[0-9][0-9]_*.py"))


def run(path, cwd=None):
    """What the example prints when its output is not a terminal, 80 columns wide."""
    result = subprocess.run([sys.executable, str(path)], capture_output=True, text=True, encoding="utf-8", cwd=cwd,
                            env={**os.environ, "COLUMNS": "80", "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"})
    if result.returncode != 0:
        raise RuntimeError(f"{path.name} failed:\n{result.stderr}")
    return result.stdout


def main():
    check = "--check" in sys.argv[1:]
    OUTPUT.mkdir(exist_ok=True)
    different = []
    for path in examples():
        saved = OUTPUT / (path.stem + ".txt")
        text = run(path)
        if not check:
            saved.write_text(text, encoding="utf-8")
            print(f"wrote {saved.relative_to(HERE.parent)}")
        elif not saved.exists() or saved.read_text(encoding="utf-8") != text:
            different.append(path.name)
    if different:
        print("output differs from the saved copy for: " + ", ".join(different))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
