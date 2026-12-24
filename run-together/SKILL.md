---
name: run-together
description: Run test files or other independent commands several at a time instead of in a for loop, with one result line per file. Use whenever more than one test file, check or script has to run, such as `for t in a b c; do lune run $t; done`, or a whole test folder.
---

# Run together

A `for` loop over test files takes as long as all of them added up. This takes about as long as the slowest one:

```bash
python ~/.claude/skills/run-together/run_together.py "lune run {}" tests/*_test.luau
```

- `{}` is the file. Quote the command; it runs without a shell, so no pipes inside it.
- Each file gets one line with its result, time and totals, and its failures below it. The whole output is in the log folder named on the last line, so there is no need to run a test again to read more of it.
- The exit code is 1 when any run failed. A test that exits 0 also counts as failed when its last total says so (`3 passed, 1 failed`). One that only prints `FAIL`, with no total, shows that line but counts as ok: read the lines.
- `-j` is how many run at once (default 8, at most half the processor's threads). `--timeout` is the seconds for one file.

## When not to

- Runs that write the same file, use the same port or drive the same Roblox Studio. Run those one by one.
- Measuring speed. Runs beside each other slow each other down.
- Renders and Blender, unless graphics memory for several is known to be free. Start with `-j 2`.
- When little memory is free: use a lower `-j`.

## Waiting for it

Run it in the foreground with a tool timeout that is long enough (up to 600000 ms). A command sent to the background and then watched with `sleep` finishes no sooner, and a watch loop that only looks for success never ends when the command fails.
