"""Git MCP server: read-only Git information for repos in approved folders."""

import os
import subprocess
from pathlib import Path

from pydantic import BaseModel
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from mcp_servers.common.security import display_path, resolve_allowed_path


mcp = MCPServer(
    "Pi Git Server",
    instructions=(
        "Read-only Git information (status, log, diff, branches) for "
        "repositories inside approved folders on the Raspberry Pi. "
        "Nothing is committed, pushed, pulled or changed."
    ),
)

GIT_TIMEOUT_SECONDS = 15
MAX_LOG_ENTRIES = 50
MAX_DIFF_CHARS = 20_000

# Settings that stop a repository's own config from making git run other
# programs while we only read (fsmonitor hooks, external diff tools, pagers).
SAFE_GIT_OPTIONS = [
    "-c", "core.fsmonitor=false",
    "-c", "core.pager=cat",
    "--no-pager",
]


class GitChange(BaseModel):
    status: str
    path: str


class GitStatus(BaseModel):
    repo: str
    branch: str | None
    upstream: str | None
    ahead: int
    behind: int
    clean: bool
    changes: list[GitChange]


class GitCommit(BaseModel):
    hash: str
    author: str
    date: str
    subject: str


class GitDiff(BaseModel):
    repo: str
    staged: bool
    stat: str
    patch: str
    truncated: bool


def _run_git(repo: Path, *args: str) -> str:
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0"}

    completed = subprocess.run(
        ["git", *SAFE_GIT_OPTIONS, "-C", str(repo), *args],
        capture_output=True,
        text=True,
        timeout=GIT_TIMEOUT_SECONDS,
        env=env,
    )

    if completed.returncode != 0:
        raise ToolError(f"git {args[0]} failed: {completed.stderr.strip()}")

    return completed.stdout


def _resolve_repo(repo: str) -> Path:
    """Check the repo is inside an approved folder and is a Git repository."""

    path = resolve_allowed_path(repo)

    if not path.is_dir():
        raise ToolError(f"'{repo}' is not a directory.")

    top_level = Path(_run_git(path, "rev-parse", "--show-toplevel").strip())

    # The repository root itself must also be inside an approved folder.
    return resolve_allowed_path(str(top_level))


@mcp.tool()
def git_status(repo: str = ".") -> GitStatus:
    """Show the current branch, ahead/behind counts and changed files.

    Args:
        repo: Repository folder. Relative paths start at the project folder.
    """

    path = _resolve_repo(repo)
    output = _run_git(path, "status", "--porcelain=v1", "--branch")

    lines = output.splitlines()
    header = lines[0][3:] if lines and lines[0].startswith("## ") else ""

    branch, upstream, ahead, behind = None, None, 0, 0

    if header:
        tracking = header.split(" [", 1)
        names = tracking[0]

        if "..." in names:
            branch, upstream = names.split("...", 1)
        else:
            branch = names

        if branch.startswith("No commits yet on "):
            branch = branch.removeprefix("No commits yet on ")

        if len(tracking) == 2:
            for part in tracking[1].rstrip("]").split(", "):
                if part.startswith("ahead "):
                    ahead = int(part.split()[1])
                elif part.startswith("behind "):
                    behind = int(part.split()[1])

    changes = [
        GitChange(status=line[:2].strip() or "?", path=line[3:])
        for line in lines[1:]
        if line
    ]

    return GitStatus(
        repo=display_path(path),
        branch=branch,
        upstream=upstream,
        ahead=ahead,
        behind=behind,
        clean=not changes,
        changes=changes,
    )


@mcp.tool()
def git_log(repo: str = ".", limit: int = 10) -> list[GitCommit]:
    """Show recent commits, newest first.

    Args:
        repo: Repository folder. Relative paths start at the project folder.
        limit: How many commits to show (1-50).
    """

    path = _resolve_repo(repo)
    count = max(1, min(limit, MAX_LOG_ENTRIES))

    output = _run_git(
        path,
        "log",
        f"-{count}",
        "--date=short",
        "--format=%h%x1f%an%x1f%ad%x1f%s",
    )

    commits = []

    for line in output.splitlines():
        commit_hash, author, date, subject = line.split("\x1f", 3)
        commits.append(
            GitCommit(hash=commit_hash, author=author, date=date, subject=subject)
        )

    return commits


@mcp.tool()
def git_diff(repo: str = ".", staged: bool = False) -> GitDiff:
    """Show uncommitted changes (summary and patch).

    Args:
        repo: Repository folder. Relative paths start at the project folder.
        staged: True for staged changes, False for unstaged changes.
    """

    path = _resolve_repo(repo)
    options = ["--no-ext-diff", "--no-textconv", "--no-color"]

    if staged:
        options.append("--cached")

    stat = _run_git(path, "diff", *options, "--stat")
    patch = _run_git(path, "diff", *options)

    return GitDiff(
        repo=display_path(path),
        staged=staged,
        stat=stat.strip(),
        patch=patch[:MAX_DIFF_CHARS],
        truncated=len(patch) > MAX_DIFF_CHARS,
    )


@mcp.tool()
def git_branches(repo: str = ".") -> list[str]:
    """List local branches; the current one is marked with '*'.

    Args:
        repo: Repository folder. Relative paths start at the project folder.
    """

    path = _resolve_repo(repo)
    output = _run_git(path, "branch", "--no-color", "--list")

    return [line.strip() for line in output.splitlines() if line.strip()]


if __name__ == "__main__":
    mcp.run()
