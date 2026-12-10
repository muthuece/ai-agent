
import os
import platform
import shutil

from pathlib import Path
from pydantic import BaseModel
from mcp.server import MCPServer


mcp = MCPServer(
    "Pi System Server",
    instructions="Provides read-only Raspberry Pi system health information."
)


# Structured response models

class MemoryUsage(BaseModel):
    total_mb: float
    used_mb: float
    available_mb: float
    usage_percent: float


class DiskUsage(BaseModel):
    path: str
    total_gb: float
    used_gb: float
    free_gb: float
    usage_percent: float


class PiStatus(BaseModel):
    hostname: str
    architecture: str
    cpu_temperature_c: float | None
    uptime_seconds: int
    load_average_1m: float
    load_average_5m: float
    load_average_15m: float
    memory: MemoryUsage
    disk: DiskUsage


# Internal helper functions

def _read_cpu_temperature() -> float | None:
    path = Path("/sys/class/thermal/thermal_zone0/temp")

    try:
        temperature = int(path.read_text().strip())
        return round(temperature / 1000.0, 1)
    except (OSError, ValueError):
        return None


def _read_uptime() -> int:
    uptime = Path("/proc/uptime").read_text().split()[0]
    return int(float(uptime))


def _read_memory_usage() -> MemoryUsage:
    values = {}

    for line in Path("/proc/meminfo").read_text().splitlines():
        key, value = line.split(":", 1)
        values[key] = int(value.strip().split()[0])

    total = values["MemTotal"]
    available = values.get("MemAvailable", values["MemFree"])
    used = max(0, total - available)

    return MemoryUsage(
        total_mb=round(total / 1024, 2),
        used_mb=round(used / 1024, 2),
        available_mb=round(available / 1024, 2),
        usage_percent=round(used / total * 100, 2)
    )


def _read_disk_usage() -> DiskUsage:
    usage = shutil.disk_usage("/")

    return DiskUsage(
        path="/",
        total_gb=round(usage.total / (1024 ** 3), 2),
        used_gb=round(usage.used / (1024 ** 3), 2),
        free_gb=round(usage.free / (1024 ** 3), 2),
        usage_percent=round(
            usage.used / usage.total * 100, 2
        )
    )


# MCP tools

@mcp.tool()
def get_cpu_temperature() -> float | None:
    """Get Raspberry Pi CPU temperature in Celsius."""

    return _read_cpu_temperature()


@mcp.tool()
def get_memory_usage() -> MemoryUsage:
    """Get Raspberry Pi RAM utilization."""

    return _read_memory_usage()


@mcp.tool()
def get_disk_usage() -> DiskUsage:
    """Get root filesystem disk utilization."""

    return _read_disk_usage()


@mcp.tool()
def get_pi_status() -> PiStatus:
    """Get overall Raspberry Pi system health information."""

    load = os.getloadavg()

    return PiStatus(
        hostname=platform.node(),
        architecture=platform.machine(),
        cpu_temperature_c=_read_cpu_temperature(),
        uptime_seconds=_read_uptime(),
        load_average_1m=round(load[0], 2),
        load_average_5m=round(load[1], 2),
        load_average_15m=round(load[2], 2),
        memory=_read_memory_usage(),
        disk=_read_disk_usage()
    )


if __name__ == "__main__":
    mcp.run()
