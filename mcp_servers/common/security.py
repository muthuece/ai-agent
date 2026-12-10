"""Path safety shared by the Filesystem and Git MCP servers.

Rule: a tool may only touch paths inside an approved root folder.
Approved roots come from MCP_ALLOWED_ROOTS in .env (separated by ":"),
and default to this project folder.

Paths are fully resolved first (".." and symlinks), so neither
"~/ai-agent/../.ssh" nor a symlink pointing outside can escape.
"""

import os
from pathlib import Path

from dotenv import load_dotenv
from mcp.server.mcpserver.exceptions import ToolError


PROJECT_ROOT = Path(__file__).resolve().parents[2]

load_dotenv(PROJECT_ROOT / ".env")

# Files that must never be readable through MCP, even inside a root.
BLOCKED_NAMES = {
    ".env",
    ".git-credentials",
    ".netrc",
    "id_rsa",
    "id_ed25519",
    "id_ecdsa",
}
BLOCKED_SUFFIXES = {".pem", ".key", ".p12", ".pfx"}
BLOCKED_DIR_NAMES = {".ssh", ".gnupg"}


class PathNotAllowedError(ToolError):
    """Raised when a path is outside the approved roots or is a secret."""


def allowed_roots() -> list[Path]:
    raw = os.getenv("MCP_ALLOWED_ROOTS", "")
    roots = [
        Path(item).expanduser().resolve()
        for item in raw.split(":")
        if item.strip()
    ]

    return roots or [PROJECT_ROOT]


def resolve_allowed_path(path: str) -> Path:
    """Resolve a user-supplied path and check it is inside an approved root.

    Relative paths are taken relative to the first approved root.
    """

    roots = allowed_roots()
    candidate = Path(path).expanduser()

    if not candidate.is_absolute():
        candidate = roots[0] / candidate

    resolved = candidate.resolve()

    if not any(resolved == root or resolved.is_relative_to(root) for root in roots):
        raise PathNotAllowedError(
            f"'{path}' is outside the approved folders: "
            + ", ".join(str(root) for root in roots)
        )

    if is_secret(resolved):
        raise PathNotAllowedError(f"'{path}' is a protected file and cannot be read.")

    return resolved


def is_secret(path: Path) -> bool:
    if path.name in BLOCKED_NAMES or path.suffix in BLOCKED_SUFFIXES:
        return True

    return any(part in BLOCKED_DIR_NAMES for part in path.parts)


def display_path(path: Path) -> str:
    """Show a path relative to its root when possible (shorter on a phone)."""

    for root in allowed_roots():
        if path == root:
            return "."
        if path.is_relative_to(root):
            return str(path.relative_to(root))

    return str(path)
