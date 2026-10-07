import os
import platform
import shutil

from mcp.server import MCPServer


mcp = MCPServer("Pi System Server")


@mcp.tool()
def get_cpu_temperature() -> float | None:
    """Return CPU temperature in Celsius when available."""

    thermal_path = "/sys/class/thermal/thermal_zone0/temp"

    try:
        with open(thermal_path, "r", encoding="utf-8") as file:
            value = int(file.read().strip())

        return round(value / 1000.0, 1)

    except (FileNotFoundError, ValueError):
        return None

def get_pi_status() -> dict:
    """Return basic Raspberry Pi system status."""

    load_1, load_5, load_15 = os.getloadavg()

    memory = shutil.disk_usage("/")

    with open("/proc/uptime", "r", encoding="utf-8") as file:
        uptime_seconds = int(float(file.readline().split()[0]))

    return {
        "hostname": platform.node(),
        "platform": platform.platform(),
        "architecture": platform.machine(),
        "load_average": {
            "1_min": load_1,
            "5_min": load_5,
            "15_min": load_15,
        },
        "root_disk": {
            "total_bytes": memory.total,
            "used_bytes": memory.used,
            "free_bytes": memory.free,
        },
        "uptime_seconds": uptime_seconds,
    }


if __name__ == "__main__":
    mcp.run()
