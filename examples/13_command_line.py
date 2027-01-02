#!/usr/bin/env python
"""The `tfmt` command draws JSONL, JSON, CSV, TSV or aligned text as a table.

In a shell it reads a file or standard input:

    tfmt data.csv
    tail -f app.jsonl | tfmt --flatten
    kubectl get pods | tfmt

This example runs the same command from Python, so that what it prints can be saved with the other examples.
Each run below shows the command line it stands for.
"""
import io
import sys

from tableformatter import cli


def tfmt(arguments, text):
    print(f"$ tfmt {arguments}".rstrip())
    sys.stdout.flush()
    cli.main(["-g", "fancy", *arguments.split()], stdin=io.BytesIO(text.encode()), stderr=sys.stdout)
    print()


CSV = """\
city,country,population,founded
Oslo,Norway,"709,037",1048
Rome,Italy,"2,746,984",-753
Reykjavík,Iceland,"139,875",1786
"""

JSONL = """\
{"time": "12:00:01", "level": "info", "msg": "started", "request": {"path": "/", "ms": 12.5}}
{"time": "12:00:02", "level": "warn", "msg": "slow", "request": {"path": "/report", "ms": 1840.0}, "retry": true}
{"time": "12:00:03", "level": "info", "msg": "stopped", "request": null}
"""

ALIGNED = """\
NAME                     READY   STATUS             RESTARTS   AGE
web-5d4f8c7b9-abcde      1/1     Running            0          5d
worker-7c9d8b6f5-xyz12   0/1     CrashLoopBackOff   12         2h
"""

DOCUMENT = '{"name": "tableformatter", "version": "2.0.0", "requires": ["wcwidth"], "typed": true}'

# --- the format is guessed from the first line; columns of numbers are right-aligned, values are not changed
tfmt("", CSV)
tfmt("-c city,population --hide-header", CSV)
tfmt("--transpose", CSV)

# --- JSON Lines: one record per line. Columns are the union of the keys; nested values print as JSON...
tfmt("", JSONL)
# --- ...or become columns of their own...
tfmt("--flatten", JSONL)
# --- ...or are drawn as tables inside their cells.
tfmt("--nested -c time,msg,request", JSONL)

# --- output of other commands: columns are cut at the blank gaps that run down every line
tfmt("", ALIGNED)
tfmt("-f words", ALIGNED)

# --- a single JSON object is drawn as fields and values
tfmt("", DOCUMENT)

# --- fitting a width. On a terminal the terminal's width is the default; in a pipe there is no limit.
tfmt("-w 60", JSONL)
tfmt("-w 44 --wrap truncate -c time,msg,request", JSONL)

# --- a line that cannot be read stops the run (rows before it are still drawn) unless --skip-invalid is given
tfmt("--skip-invalid", '{"id": 1}\nthis line is not JSON\n{"id": 2}\n')
