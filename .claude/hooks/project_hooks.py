"""Claude Code hooks for this repository. Standard library only.

    python3 .claude/hooks/project_hooks.py <mode>     (the event arrives as JSON on stdin)

Modes, wired in .claude/settings.json:

* ``edit-guard``  PreToolUse on Edit/Write/NotebookEdit: no edit of a tracked
  file while on ``main``, and no hand edit of a generated file.
* ``bash-guard``  PreToolUse on Bash: no bypass of the commit checks, no forced
  staging, no push to ``main``, no check piped into another command, no
  read-write handle on the processed data.
* ``post-edit``   PostToolUse on Edit/Write: format the edited Python file, then
  run the fast tests.

Exit status 2 blocks the tool call (PreToolUse) or reports back to the model
(PostToolUse); the reason goes to standard error. Guards fail open: a hook that
cannot decide lets the call through. They only see Claude's own tool calls, so
pre-commit, ``just check`` and the GitHub ruleset on ``main`` remain the real
gates.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

BLOCK = 2

# --------------------------------------------------------------------- git


def _git(cwd: Path, *args: str) -> str | None:
    """Return the trimmed output of a git command, or None if it failed."""
    try:
        done = subprocess.run(
            ["git", "-C", str(cwd), *args], capture_output=True, text=True, timeout=10, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout.strip() if done.returncode == 0 else None


def repo_root(start: Path) -> Path | None:
    """Return the top level of the git repository that contains ``start``."""
    top = _git(start, "rev-parse", "--show-toplevel")
    return Path(top) if top else None


# -------------------------------------------------------------- edit-guard

GENERATED: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"^uv\.lock$"), "the lock is generated: change pyproject.toml and run `uv lock`"),
    (
        re.compile(r"^data/processed/"),
        "a pipeline output: change the stage and rebuild, or add an entry under data/overrides/",
    ),
    (
        re.compile(r"^site/public/data/"),
        "exported by the pipeline: rebuild the export instead of editing it",
    ),
)

ON_MAIN = (
    "Blocked: {path} is a repository file and the current branch is `main`. "
    "Create a branch first (`git switch -c <type>/<slug>`); changes reach `main` by pull request."
)


def generated_reason(relative: str) -> str | None:
    """Return why a repository-relative path must not be edited by hand."""
    for pattern, reason in GENERATED:
        if pattern.search(relative):
            return f"Blocked: {relative} is {reason}."
    return None


def edit_block_reason(path: str, cwd: Path) -> str | None:
    """Return the reason an edit of ``path`` is refused, or None to allow it."""
    if not path:
        return None
    target = Path(path).expanduser()
    if not target.is_absolute():
        target = cwd / target
    target = target.resolve()
    probe = target if target.is_dir() else target.parent
    while not probe.exists():  # a file about to be created in a new directory
        if probe == probe.parent:
            return None
        probe = probe.parent
    root = repo_root(probe)
    if root is None:
        return None  # outside any repository
    try:
        relative = target.relative_to(root.resolve()).as_posix()
    except ValueError:
        return None
    reason = generated_reason(relative)
    if reason:
        return reason
    if _git(probe, "branch", "--show-current") != "main":
        return None
    ignored = subprocess.run(
        ["git", "-C", str(probe), "check-ignore", "-q", str(target)],
        capture_output=True,
        check=False,
    )
    if ignored.returncode == 0:
        return None  # git-ignored files (local data, caches) may change anywhere
    return ON_MAIN.format(path=relative)


# -------------------------------------------------------------- bash-guard

# Heredoc bodies are text (commit messages, file contents), not commands.
HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1.*?\n.*?\n\s*\2\b", re.DOTALL)
QUOTED = re.compile(r"'[^']*'|\"(?:[^\"\\]|\\.)*\"")

NO_VERIFY = re.compile(r"\bgit\b[^|;&]*\b(commit|push|merge)\b[^|;&]*--no-verify\b")
FORCE_ADD = re.compile(r"\bgit\b[^|;&]*\badd\b[^|;&]*(\s-f\b|\s--force\b|\s-[a-zA-Z]*f[a-zA-Z]*\b)")
ADMIN_MERGE = re.compile(r"\bgh\s+pr\s+merge\b[^|;&]*--admin\b")
PUSH = re.compile(r"\bgit\b[^|;&]*\bpush\b([^|;&]*)")
PUSH_TO_MAIN = re.compile(r"(^|[\s:+])main(\s|$)")
FORCE_PUSH = re.compile(r"(\s--force\b(?!-with-lease)|\s-f\b)")
# A redirection such as `2>&1` may sit between the check and the pipe; `&&` may not.
CHECK_STAGE = re.compile(r"\b(just\s+check|just\s+test|pytest)\b(?:[^|;&]|>&|&>)*\|(?!\|)")
PROCESSED = re.compile(r"data/processed/[^\s'\")]*\.duckdb\b")
DUCKDB_CLI = re.compile(r"(^|[\s;&|(])duckdb\s")
READ_ONLY = re.compile(r"-readonly\b|read_only\s*=\s*True|READ_ONLY", re.IGNORECASE)

BASH_RULES = (
    "Blocked: `--no-verify` skips the commit checks. Fix what they report instead.",
    (
        "Blocked: `git add --force` would stage a git-ignored file (raw data never enters the "
        "repository). Stage explicit, tracked paths."
    ),
    "Blocked: `gh pr merge --admin` bypasses the checks. Fix the branch and merge normally.",
    "Blocked: pushing to `main`. Push the branch and open a pull request.",
    (
        "Blocked: a force push rewrites published history. Use `--force-with-lease` on your own "
        "branch only if you must."
    ),
    (
        "Blocked: a check piped into another command hides its exit status, so a red run reads "
        "as green. Redirect to a file instead: "
        '`just check > "$TMPDIR/check.log" 2>&1; echo exit=$?`.'
    ),
    (
        "Blocked: open the processed DuckDB file read-only (`duckdb -readonly`, "
        "`read_only=True`). Only the pipeline writes it."
    ),
)


def _commands_only(command: str) -> str:
    """Strip heredoc bodies and quoted strings, which are data, not commands."""
    return QUOTED.sub("''", HEREDOC.sub("", command))


def bash_block_reason(command: str, branch: str | None = None) -> str | None:
    """Return the reason a shell command is refused, or None to allow it."""
    bare = _commands_only(command)
    if NO_VERIFY.search(bare):
        return BASH_RULES[0]
    if FORCE_ADD.search(bare):
        return BASH_RULES[1]
    if ADMIN_MERGE.search(bare):
        return BASH_RULES[2]
    for push in PUSH.finditer(bare):
        arguments = push.group(1)
        names_main = PUSH_TO_MAIN.search(arguments) is not None
        bare_push_on_main = branch == "main" and not re.search(
            r"\s[\w./-]+\s+[\w./:+-]+", arguments
        )
        if names_main or bare_push_on_main:
            return BASH_RULES[3]
        if FORCE_PUSH.search(arguments):
            return BASH_RULES[4]
    if CHECK_STAGE.search(bare):
        return BASH_RULES[5]
    opens_database = (
        DUCKDB_CLI.search(bare) is not None
        or "duckdb.connect" in command
        or "ATTACH" in command.upper()
    )
    if PROCESSED.search(command) and opens_database and not READ_ONLY.search(command):
        return BASH_RULES[6]
    return None


# --------------------------------------------------------------- post-edit

TEST_TIMEOUT = 150


def _tool(root: Path, name: str) -> list[str] | None:
    """Return the command for a tool from the project's environment, if installed."""
    local = root / ".venv" / "bin" / name
    return [str(local)] if local.exists() else None


def post_edit(path: str, cwd: Path) -> str | None:
    """Format an edited Python file and run the fast tests; return a failure report."""
    if not path.endswith(".py"):
        return None
    target = Path(path).expanduser()
    if not target.is_absolute():
        target = cwd / target
    if not target.exists():
        return None
    root = repo_root(target.parent)
    if root is None:
        return None
    ruff = _tool(root, "ruff")
    if ruff:
        subprocess.run([*ruff, "format", "-q", str(target)], cwd=root, check=False, timeout=60)
        subprocess.run(
            [*ruff, "check", "-q", "--fix", "--select", "I", str(target)],
            cwd=root,
            check=False,
            timeout=60,
        )
    pytest = _tool(root, "pytest")
    if not pytest or not (root / "tests").is_dir():
        return None
    try:
        done = subprocess.run(
            [*pytest, "-q", "-x", "-m", "not slow", "--no-header", "-p", "no:cacheprovider"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
            timeout=TEST_TIMEOUT,
        )
    except subprocess.TimeoutExpired:
        return f"Fast tests did not finish in {TEST_TIMEOUT}s after editing {target.name}."
    if done.returncode in (0, 5):  # 5: no tests collected
        return None
    tail = "\n".join((done.stdout + done.stderr).strip().splitlines()[-25:])
    return f"Fast tests fail after editing {target.name}:\n{tail}"


# -------------------------------------------------------------------- main


def _event() -> dict[str, object]:
    try:
        loaded = json.load(sys.stdin)
    except (json.JSONDecodeError, OSError):
        return {}
    return loaded if isinstance(loaded, dict) else {}


def main(argv: list[str]) -> int:
    """Dispatch on the mode given on the command line."""
    if len(argv) != 2:
        return 1  # non-blocking error
    mode = argv[1]
    event = _event()
    tool_input = event.get("tool_input")
    fields = tool_input if isinstance(tool_input, dict) else {}
    cwd = Path(str(event.get("cwd") or Path.cwd()))

    reason: str | None = None
    if mode == "edit-guard":
        path = fields.get("file_path") or fields.get("notebook_path") or ""
        reason = edit_block_reason(str(path), cwd)
    elif mode == "bash-guard":
        reason = bash_block_reason(
            str(fields.get("command") or ""), _git(cwd, "branch", "--show-current")
        )
    elif mode == "post-edit":
        reason = post_edit(str(fields.get("file_path") or ""), cwd)
    else:
        return 1
    if reason:
        print(reason, file=sys.stderr)
        return BLOCK
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
