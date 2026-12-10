"""Turn MCP tool results into short, phone-friendly text."""

from typing import Any


def format_uptime(seconds: int) -> str:
    days, remainder = divmod(int(seconds), 86400)
    hours, remainder = divmod(remainder, 3600)
    minutes = remainder // 60

    return f"{days}d {hours}h {minutes}m"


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
