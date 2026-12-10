"""Filesystem MCP server: read-only access to approved folders."""

from pydantic import BaseModel
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from mcp_servers.common.security import (
    allowed_roots,
    display_path,
    resolve_allowed_path,
)


mcp = MCPServer(
    "Pi Filesystem Server",
    instructions=(
        "Read-only access to files in approved folders on the Raspberry Pi. "
        "Secrets such as .env and SSH keys are never readable."
    ),
)

MAX_ENTRIES = 200
MAX_READ_BYTES = 50_000


class DirectoryEntry(BaseModel):
    name: str
    type: str  # "file", "dir" or "link"
    size_bytes: int | None


class DirectoryListing(BaseModel):
    path: str
    entries: list[DirectoryEntry]
    truncated: bool


class FileContent(BaseModel):
    path: str
    size_bytes: int
    content: str
    truncated: bool


@mcp.tool()
def list_allowed_roots() -> list[str]:
    """List the folders this server is allowed to read."""

    return [str(root) for root in allowed_roots()]


@mcp.tool()
def list_directory(path: str = ".") -> DirectoryListing:
    """List files and folders in a directory inside an approved folder.

    Args:
        path: Directory to list. Relative paths start at the project folder.
    """

    directory = resolve_allowed_path(path)

    if not directory.is_dir():
        raise ToolError(f"'{path}' is not a directory.")

    children = sorted(
        directory.iterdir(),
        key=lambda child: (not child.is_dir(), child.name.lower()),
    )

    entries = []

    for child in children[:MAX_ENTRIES]:
        if child.is_symlink():
            kind, size = "link", None
        elif child.is_dir():
            kind, size = "dir", None
        else:
            kind, size = "file", child.stat().st_size

        entries.append(DirectoryEntry(name=child.name, type=kind, size_bytes=size))

    return DirectoryListing(
        path=display_path(directory),
        entries=entries,
        truncated=len(children) > MAX_ENTRIES,
    )


@mcp.tool()
def read_text_file(path: str, max_bytes: int = 20_000) -> FileContent:
    """Read a text file inside an approved folder.

    Args:
        path: File to read. Relative paths start at the project folder.
        max_bytes: Read at most this many bytes (limit 50000).
    """

    file_path = resolve_allowed_path(path)

    if not file_path.is_file():
        raise ToolError(f"'{path}' is not a file.")

    limit = max(1, min(max_bytes, MAX_READ_BYTES))
    size = file_path.stat().st_size

    with file_path.open("rb") as handle:
        data = handle.read(limit)

    if b"\x00" in data:
        raise ToolError(f"'{path}' looks like a binary file.")

    return FileContent(
        path=display_path(file_path),
        size_bytes=size,
        content=data.decode("utf-8", errors="replace"),
        truncated=size > limit,
    )


@mcp.tool()
def find_files(pattern: str, path: str = ".") -> list[str]:
    """Find files by name pattern (for example "*.py") under a directory.

    Args:
        pattern: Glob pattern matched against file names.
        path: Directory to search. Relative paths start at the project folder.
    """

    directory = resolve_allowed_path(path)

    if not directory.is_dir():
        raise ToolError(f"'{path}' is not a directory.")

    skip_dirs = {".git", ".venv", "__pycache__", "node_modules"}
    matches = []

    for match in directory.rglob(pattern):
        if skip_dirs.intersection(match.relative_to(directory).parts):
            continue
        if not match.is_file():
            continue

        try:
            # Re-check: a symlink could point outside the approved folders.
            safe = resolve_allowed_path(str(match))
        except ToolError:
            continue

        matches.append(display_path(safe))

        if len(matches) >= MAX_ENTRIES:
            break

    return sorted(matches)


if __name__ == "__main__":
    mcp.run()
