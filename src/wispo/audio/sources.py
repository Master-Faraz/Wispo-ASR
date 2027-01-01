"""Resolve microphone choices to ALSA devices and optional PipeWire nodes.

PipeWire numeric IDs are transient. Use them only for discovery and save
the node name when the user selects a specific microphone.
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass


@dataclass(frozen=True)
class MicTarget:
    # ALSA device passed to snd_pcm_open. "pipewire" plus a target records
    # one specific source. "default" is whatever the session calls default.
    alsa_device: str
    pipewire_target: str | None
    description: str


_SOURCE_LINE = re.compile(r"(\d+)\.\s+(.+?)(?:\s+\[vol:.*)?$")
_NODE_NAME = re.compile(r'node\.name\s*=\s*"([^"]+)"')


def parse_wpctl_sources(status: str) -> list[tuple[int, str]]:
    """Return (id, description) for sources in the Audio section only."""
    in_audio = False
    in_sources = False
    found: list[tuple[int, str]] = []
    for raw in status.splitlines():
        line = raw.strip()
        if line == "Audio":
            in_audio = True
            in_sources = False
            continue
        if in_audio and line == "Video":
            break
        if not in_audio:
            continue
        if "Sources:" in line:
            in_sources = True
            continue
        if in_sources and any(
            label in line for label in ("Filters:", "Sinks:", "Streams:", "Settings")
        ):
            in_sources = False
            continue
        if not in_sources:
            continue
        match = _SOURCE_LINE.search(line)
        if match is None:
            continue
        description = match.group(2).strip().lstrip("* ").strip()
        if "monitor" in description.lower():
            continue
        found.append((int(match.group(1)), description))
    return found


def choose_source(sources: list[tuple[int, str]]) -> tuple[int, str] | None:
    if not sources:
        return None
    for source_id, description in sources:
        if "digital microphone" in description.lower():
            return source_id, description
    for source_id, description in sources:
        if "microphone" in description.lower():
            return source_id, description
    return sources[0]


def _wpctl(*args: str) -> str:
    """Treat unavailable PipeWire metadata as an empty discovery result."""
    try:
        result = subprocess.run(
            ["wpctl", *args], check=False, capture_output=True, text=True, timeout=2.0
        )
    except (OSError, subprocess.TimeoutExpired, UnicodeError):
        return ""
    return result.stdout if result.returncode == 0 else ""


def _node_name(source_id: int) -> str | None:
    match = _NODE_NAME.search(_wpctl("inspect", str(source_id)))
    return match.group(1) if match else None


def list_microphones() -> list[tuple[str, str]]:
    """Return stable PipeWire node names and display labels for Settings."""
    devices = []
    for source_id, description in parse_wpctl_sources(_wpctl("status")):
        # A device can disappear between the status and inspect calls.
        node = _node_name(source_id)
        if node:
            devices.append((node, description))
    return devices


def resolve_mic(device: str) -> MicTarget:
    """Turn the config device into an ALSA name and an optional PipeWire target."""
    if device not in {"auto", "default", "pipewire"}:
        return MicTarget("pipewire", device, device)
    if device == "auto":
        # Inspect only the preferred source on startup. ALSA's default route
        # remains usable even when WirePlumber cannot enumerate the devices.
        chosen = choose_source(parse_wpctl_sources(_wpctl("status")))
        if chosen is not None:
            source_id, description = chosen
            node = _node_name(source_id)
            if node:
                return MicTarget("pipewire", node, description)
    alsa = "pipewire" if device == "pipewire" else "default"
    return MicTarget(alsa, None, device)
