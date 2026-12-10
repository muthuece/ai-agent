"""Turn MCP tool results into short, phone-friendly text."""

from typing import Any


# Telegram rejects messages over 4096 characters.
TELEGRAM_LIMIT = 3900


def unwrap(result: Any) -> Any:
    """MCP wraps non-object results (lists, numbers) as {"result": ...}."""

    if isinstance(result, dict) and set(result) == {"result"}:
        return result["result"]

    return result


def fit_message(text: str) -> str:
    if len(text) <= TELEGRAM_LIMIT:
        return text

    return text[:TELEGRAM_LIMIT] + "\n… (truncated)"


def format_uptime(seconds: int) -> str:
    days, remainder = divmod(int(seconds), 86400)
    hours, remainder = divmod(remainder, 3600)
    minutes = remainder // 60

    return f"{days}d {hours}h {minutes}m"


def format_size(size: int | None) -> str:
    if size is None:
        return ""

    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024

    return ""


def format_pi_status(status: dict[str, Any]) -> str:
    """Format the get_pi_status() result for a Telegram message."""

    temperature = status.get("cpu_temperature_c")
    temperature_text = (
        f"{temperature:.1f}°C" if temperature is not None else "unavailable"
    )

    memory = status["memory"]
    disk = status["disk"]

    lines = [
        "Raspberry Pi Status",
        "",
        f"Hostname: {status['hostname']}",
        f"Architecture: {status['architecture']}",
        f"CPU Temperature: {temperature_text}",
        f"Uptime: {format_uptime(status['uptime_seconds'])}",
        (
            "Load (1/5/15 min): "
            f"{status['load_average_1m']} / "
            f"{status['load_average_5m']} / "
            f"{status['load_average_15m']}"
        ),
        "",
        (
            f"Memory: {memory['used_mb']:.0f} / {memory['total_mb']:.0f} MB "
            f"({memory['usage_percent']}%)"
        ),
        (
            f"Disk ({disk['path']}): {disk['used_gb']} / {disk['total_gb']} GB "
            f"({disk['usage_percent']}%)"
        ),
        "",
        "Status: Online",
    ]

    return "\n".join(lines)


def format_git_status(status: dict[str, Any]) -> str:
    branch = status.get("branch") or "(detached)"
    lines = [f"Git status: {status['repo']}", f"Branch: {branch}"]

    if status.get("upstream"):
        sync = []
        if status["ahead"]:
            sync.append(f"{status['ahead']} ahead")
        if status["behind"]:
            sync.append(f"{status['behind']} behind")
        lines.append(
            f"Upstream: {status['upstream']} "
            f"({', '.join(sync) if sync else 'in sync'})"
        )
    else:
        lines.append("Upstream: none")

    if status["clean"]:
        lines.append("\nWorking tree clean.")
    else:
        lines.append(f"\nChanges ({len(status['changes'])}):")
        lines.extend(
            f"  {change['status']:>2} {change['path']}"
            for change in status["changes"]
        )

    return fit_message("\n".join(lines))


def format_git_log(commits: list[dict[str, Any]]) -> str:
    if not commits:
        return "No commits yet."

    lines = ["Recent commits:"]
    lines.extend(
        f"{commit['hash']} {commit['date']}  {commit['subject']}"
        for commit in commits
    )

    return fit_message("\n".join(lines))


def format_listing(listing: dict[str, Any]) -> str:
    lines = [f"{listing['path']}/"]

    for entry in listing["entries"]:
        if entry["type"] == "dir":
            lines.append(f"  📁 {entry['name']}/")
        elif entry["type"] == "link":
            lines.append(f"  🔗 {entry['name']}")
        else:
            lines.append(f"  📄 {entry['name']}  {format_size(entry['size_bytes'])}")

    if not listing["entries"]:
        lines.append("  (empty)")

    if listing["truncated"]:
        lines.append("  … more entries not shown")

    return fit_message("\n".join(lines))


def format_file(file: dict[str, Any]) -> str:
    header = f"{file['path']} ({format_size(file['size_bytes'])})"

    if file["truncated"]:
        header += " — showing the start only"

    return fit_message(f"{header}\n\n{file['content']}")


def format_file_list(paths: list[str]) -> str:
    if not paths:
        return "No matching files."

    return fit_message(f"Found {len(paths)}:\n" + "\n".join(paths))
