import os
import shutil
from pathlib import Path


def battery():
    for supply in sorted(Path("/sys/class/power_supply").glob("BAT*")):
        percent = (supply / "capacity").read_text().strip()
        state = (supply / "status").read_text().strip().lower()
        return f"Battery {percent}%, {state}."
    return "No battery found."


def memory():
    info = dict(line.split(":", 1) for line in Path("/proc/meminfo").read_text().splitlines())
    gb = lambda key: int(info[key].split()[0]) / 1024**2
    return f"{gb('MemAvailable'):.0f} of {gb('MemTotal'):.0f} gigabytes of memory free."


def disk():
    return f"{shutil.disk_usage(Path.home()).free / 1e9:.0f} gigabytes of disk free."


def cpu():
    percent = min(100, round(100 * os.getloadavg()[0] / os.cpu_count()))
    return f"CPU load about {percent}%."


def run(what="status"):
    reports = {"battery": battery, "memory": memory, "ram": memory, "disk": disk, "storage": disk, "cpu": cpu}
    if report := reports.get(what.lower()):
        return report()
    return " ".join(f() for f in (battery, memory, disk, cpu))
