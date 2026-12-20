"""Formatting helpers."""
from __future__ import annotations


def fmt_bytes(n: float) -> str:
    if n is None or n <= 0:
        return "—"
    units = ["B", "KB", "MB", "GB", "TB"]
    i = 0
    while n >= 1024 and i < len(units) - 1:
        n /= 1024
        i += 1
    return f"{n:.2f} {units[i]}" if i else f"{int(n)} B"


def fmt_speed(bps: float) -> str:
    return fmt_bytes(bps) + "/s" if bps > 0 else "—"


def fmt_eta(seconds: float) -> str:
    if seconds < 0:
        return "—"
    seconds = int(seconds)
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}h {m}m"
    if m:
        return f"{m}m {s}s"
    return f"{s}s"
