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

PIP_LIST = """\
Package   Version Editable project location
--------- ------- -------------------------
attrs     26.1.0
my-pkg    1.0     /home/ann/src/my-pkg
"""

TOP = """\
top - 21:23:35 up 11 days,  4:27,  0 user,  load average: 0.11, 0.19, 0.19
Tasks: 167 total,   1 running, 166 sleeping,   0 stopped,   0 zombie

    PID USER      PR  NI    VIRT    RES S  %CPU COMMAND
    657 root      20   0 2992756  75384 S  18.2 containerd
     12 ann       20   0    7000   3000 S   0.0 bash
"""

LS = """\
total 12
-rw-r--r-- 1 ann staff  7875 Jan  1 20:12 CHANGELOG.md
drwxr-xr-x 3 ann staff  4096 Dec  8 20:12 docs
"""

WRAPPED = '{"blockdevices": [{"name": "sda", "size": "356.9M", "ro": true}, {"name": "sdb", "size": "1T", "ro": false}]}'

DOCUMENT = '{"name": "tableformatter", "version": "1.0.0", "requires": ["wcwidth"], "typed": true}'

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
# --- a rule under the header marks the columns out exactly, and is not a row itself
tfmt("", PIP_LIST)
# --- summary lines before the table are skipped by count
tfmt("--skip 3", TOP)
# --- a first line that does not line up with the rest is not taken for a header (`ls -l`)
tfmt("", LS)

# --- a single JSON object is drawn as fields and values
tfmt("", DOCUMENT)
# --- ...and an object that only wraps an array of records is drawn as those records
tfmt("", WRAPPED)

# --- fitting a width. On a terminal the terminal's width is the default; in a pipe there is no limit.
tfmt("-w 60", JSONL)
tfmt("-w 44 --wrap truncate -c time,msg,request", JSONL)

# --- a line that cannot be read stops the run (rows before it are still drawn) unless --skip-invalid is given
tfmt("--skip-invalid", '{"id": 1}\nthis line is not JSON\n{"id": 2}\n')
