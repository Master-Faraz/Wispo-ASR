"""CPU and process memory measurements for the benchmark."""

import resource
from pathlib import Path

import psutil


def process_rss_mb() -> float:
    return psutil.Process().memory_info().rss / (1024 * 1024)


def peak_rss_mb() -> float:
    # Linux reports ru_maxrss in kilobytes.
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024


def cpu_model() -> str:
    for line in Path("/proc/cpuinfo").read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("model name"):
            return line.split(":", 1)[1].strip()
    return "unknown"


def ram_total_gb() -> float:
    return psutil.virtual_memory().total / (1024**3)
