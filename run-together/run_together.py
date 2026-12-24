"""Runs one command over many files, several at a time, and prints one line per file.

    python run_together.py [-j 8] [--timeout 600] "lune run {}" tests/a_test.luau tests/b_test.luau

`{}` is the file. The slowest files of the last time start first. The exit code
is 1 when any run failed or its last total says "1 failed" or more, and every run's whole output stays in a log file.
"""

import argparse
import concurrent.futures
import glob
import hashlib
import json
import os
import pathlib
import re
import shlex
import subprocess
import sys
import tempfile
import time

FAILED = re.compile(r"^\s*(FAIL|not ok)\b|\bTraceback\b|\berror:", re.IGNORECASE)
TOTAL = re.compile(r"\b\d+ (passed|failed|ok)\b")
TOTAL_FAILED = re.compile(r"\b[1-9]\d* failed\b")
SHOWN_FAILURES = 5


def read_arguments():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", help='the command, with {} for the file, such as "lune run {}"')
    parser.add_argument("files", nargs="+", help="files, or patterns such as tests/*_test.luau")
    parser.add_argument("-j", "--jobs", type=int, default=min(8, max(1, (os.cpu_count() or 2) // 2)))
    parser.add_argument("--timeout", type=float, default=600, help="seconds for one file (default 600)")
    arguments = parser.parse_args()

    if "{}" not in arguments.command:
        parser.error("the command needs {} where the file goes")

    if arguments.jobs < 1:
        parser.error("--jobs has to be at least 1")

    return arguments


def expand(patterns):
    files = []

    for pattern in patterns:
        found = sorted(glob.glob(pattern, recursive=True)) if glob.has_magic(pattern) else [pattern]

        if not found:
            sys.exit(f"Nothing matches {pattern}")

        files += found

    return list(dict.fromkeys(files))


def stop(process):
    """Ends the run and whatever it started."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True)
    else:
        os.killpg(process.pid, 9)

    process.wait()


def run(command, file, log, timeout):
    # In a Windows path, a backslash is not an escape
    command = command.replace("\\", "/") if os.name == "nt" else command
    words = [word.replace("{}", file) for word in shlex.split(command)]
    started = time.monotonic()

    with open(log, "wb") as output:
        try:
            process = subprocess.Popen(
                words,
                stdin=subprocess.DEVNULL,
                stdout=output,
                stderr=subprocess.STDOUT,
                start_new_session=os.name != "nt",
            )
        except OSError as error:
            output.write(str(error).encode())
            return "could not start", time.monotonic() - started

        try:
            code = process.wait(timeout)
            result = "ok" if code == 0 else f"exit {code}"
        except subprocess.TimeoutExpired:
            stop(process)
            result = f"stopped after {timeout:g} s"

    return result, time.monotonic() - started


def describe(file, result, seconds, log):
    lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
    totals = [line.strip() for line in lines if TOTAL.search(line)]
    failures = [line.strip() for line in lines if FAILED.search(line)]

    # A suite can fail and still exit 0
    if result == "ok" and totals and TOTAL_FAILED.search(totals[-1]):
        result = "failed"

    print(f"{result:<16} {seconds:6.1f} s  {file}  {totals[-1][:100] if totals else ''}".rstrip())

    for line in failures[:SHOWN_FAILURES]:
        print(f"    {line[:200]}")

    if len(failures) > SHOWN_FAILURES:
        print(f"    and {len(failures) - SHOWN_FAILURES} more")

    if result != "ok" and not failures:
        for line in lines[-3:]:
            print(f"    {line[:200]}")

    sys.stdout.flush()
    return result == "ok"


def main():
    arguments = read_arguments()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    files = expand(arguments.files)
    folder = pathlib.Path(tempfile.mkdtemp(prefix="run-together-"))
    key = hashlib.sha256(f"{os.getcwd()}\n{arguments.command}".encode()).hexdigest()[:16]
    history = pathlib.Path(tempfile.gettempdir()) / f"run-together-times-{key}.json"

    try:
        times = json.loads(history.read_text())
    except (OSError, ValueError):
        times = {}

    # One long run started last would leave the others waiting for it
    files.sort(key=lambda file: -times.get(file, float("inf")))
    started = time.monotonic()
    failed = 0

    with concurrent.futures.ThreadPoolExecutor(arguments.jobs) as pool:
        runs = {}

        for index, file in enumerate(files):
            log = folder / f"{index:03}-{pathlib.Path(file).stem}.log"
            runs[pool.submit(run, arguments.command, file, log, arguments.timeout)] = file, log

        for done in concurrent.futures.as_completed(runs):
            file, log = runs[done]
            result, seconds = done.result()
            times[file] = seconds
            failed += not describe(file, result, seconds, log)

    history.write_text(json.dumps(times))
    took = time.monotonic() - started
    alone = sum(times[file] for file in files)
    print(f"{len(files) - failed} ok, {failed} failed in {took:.1f} s ({alone:.1f} s of runs). Logs: {folder}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
