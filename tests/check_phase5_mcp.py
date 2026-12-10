"""Phase 5 check: Filesystem and Git MCP servers over stdio.

Checks the tools work AND that the safety rules hold.

Run from the project root:
    python -m tests.check_phase5_mcp
"""

import asyncio
from pathlib import Path

from agent.mcp_client import PROJECT_ROOT, MCPToolError, call_tool, list_tools


failures = []


def check(condition: bool, label: str) -> None:
    print(("  PASS " if condition else "  FAIL ") + label)

    if not condition:
        failures.append(label)


async def expect_refused(server: str, tool: str, arguments: dict, label: str) -> None:
    try:
        await call_tool(server, tool, arguments)
    except MCPToolError as error:
        check(True, f"{label} -> refused ({error})")
        return

    check(False, f"{label} -> was NOT refused")


async def main() -> None:
    print("Tools:")
    for server in ("filesystem", "git"):
        print(f"  {server}: {', '.join(sorted(await list_tools(server)))}")

    print("\nFilesystem: normal use")
    roots = (await call_tool("filesystem", "list_allowed_roots"))["result"]
    check(roots == [str(PROJECT_ROOT)], f"allowed roots = {roots}")

    listing = await call_tool("filesystem", "list_directory", {"path": "."})
    names = {entry["name"] for entry in listing["entries"]}
    check({"agent", "mcp_servers", "README.md"} <= names, "list_directory('.') shows project files")

    readme = await call_tool("filesystem", "read_text_file", {"path": "README.md"})
    check(readme["content"].startswith("# AI Pi Agent"), "read_text_file('README.md')")

    found = (await call_tool("filesystem", "find_files", {"pattern": "server.py"}))["result"]
    check("mcp_servers/git/server.py" in found, f"find_files('server.py') -> {len(found)} files")

    print("\nFilesystem: safety rules")
    await expect_refused("filesystem", "read_text_file", {"path": ".env"}, "read .env")
    await expect_refused("filesystem", "read_text_file", {"path": "/etc/passwd"}, "read /etc/passwd")
    await expect_refused("filesystem", "read_text_file", {"path": "../.bash_history"}, "read ../.bash_history")
    await expect_refused("filesystem", "list_directory", {"path": "~/.ssh"}, "list ~/.ssh")
    await expect_refused("filesystem", "read_text_file", {"path": "mcp_servers/../../.profile"}, "escape with ..")

    env_hits = (await call_tool("filesystem", "find_files", {"pattern": ".env"}))["result"]
    check(env_hits == [], "find_files('.env') hides secrets")

    link = PROJECT_ROOT / "_symlink_escape_test"
    try:
        link.symlink_to(Path.home())
        await expect_refused("filesystem", "list_directory", {"path": link.name}, "symlink pointing outside")
    finally:
        link.unlink(missing_ok=True)

    print("\nGit: normal use")
    status = await call_tool("git", "git_status", {"repo": "."})
    check(status["branch"] == "main", f"git_status branch={status['branch']} clean={status['clean']}")

    commits = (await call_tool("git", "git_log", {"limit": 3}))["result"]
    check(len(commits) == 3, "git_log(limit=3): " + "; ".join(c["subject"] for c in commits))

    diff = await call_tool("git", "git_diff", {})
    check("stat" in diff, f"git_diff stat lines: {len(diff['stat'].splitlines())}")

    branches = (await call_tool("git", "git_branches", {}))["result"]
    check(any(b.startswith("* ") for b in branches), f"git_branches: {branches}")

    print("\nGit: safety rules")
    await expect_refused("git", "git_status", {"repo": "/"}, "git_status on /")
    await expect_refused("git", "git_log", {"repo": "~"}, "git_log on home folder")

    print()
    if failures:
        raise SystemExit(f"{len(failures)} check(s) failed: {failures}")

    print("All Phase 5 checks passed!")


if __name__ == "__main__":
    asyncio.run(main())
