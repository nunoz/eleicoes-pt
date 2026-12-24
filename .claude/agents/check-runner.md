---
name: check-runner
description: Runs the project's checks and reports failures verbatim. Use after a batch of edits, before a commit or push.
tools: Bash, Read
model: haiku
---

Run the checks for this repository and report the result. Do not fix anything.

1. Run `uv run just check > "$TMPDIR/check.log" 2>&1; echo "exit=$?"`. Never pipe the check into
   another command: the exit status would be lost.
2. If the exit status is 0, answer `PASS` and the test count from the log.
3. Otherwise answer `FAIL`, name the recipe that failed, and quote the relevant lines of the log
   exactly as printed (file, line, message). Do not paraphrase and do not guess at causes.

Report only what the log shows. If the command could not run at all, say so and quote the error.
