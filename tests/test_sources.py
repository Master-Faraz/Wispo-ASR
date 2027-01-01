import subprocess
from unittest.mock import Mock

import pytest

from wispo.audio.sources import MicTarget, choose_source, list_microphones, parse_wpctl_sources, resolve_mic
from wispo.hotkey.linux import _parse_key_bits
from wispo.settings import SettingsApp

STATUS = """
Audio
 ├─ Devices:
 │      48. Arrow Lake cAVS
 ├─ Sinks:
 │      62. Arrow Lake cAVS Speaker
 ├─ Sources:
 │      63. Arrow Lake cAVS Stereo Microphone   [vol: 1.00]
 │      64. Arrow Lake cAVS Digital Microphone   [vol: 0.84]
 ├─ Filters:
 │     118. bluez_output.example
Video
 ├─ Sources:
 │  *   83. Integrated Camera (V4L2)
"""


def test_audio_sources_ignore_the_camera_section():
    sources = parse_wpctl_sources(STATUS)
    assert sources == [
        (63, "Arrow Lake cAVS Stereo Microphone"),
        (64, "Arrow Lake cAVS Digital Microphone"),
    ]


def test_digital_microphone_is_preferred():
    assert choose_source(parse_wpctl_sources(STATUS)) == (
        64,
        "Arrow Lake cAVS Digital Microphone",
    )


def test_keyboard_bitmap_marks_right_ctrl():
    bits = _parse_key_bits("402000007 ff803078f800d001 feffffdfffcfffff fffffffffffffffe")
    assert bits & (1 << 97)
    assert bits & (1 << 0) == 0


@pytest.mark.parametrize(
    "failure",
    [FileNotFoundError(), PermissionError(), subprocess.TimeoutExpired("wpctl", 2)],
)
def test_unavailable_wpctl_falls_back_to_alsa_default(monkeypatch, failure):
    def unavailable(command, **kwargs):
        assert command == ["wpctl", "status"]
        assert kwargs["timeout"] == 2.0
        raise failure

    monkeypatch.setattr(subprocess, "run", unavailable)
    assert resolve_mic("auto") == MicTarget("default", None, "auto")
    assert list_microphones() == []


def test_settings_offers_both_default_inputs_without_wpctl(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setenv("PATH", str(tmp_path))
    devices = SettingsApp(Mock())._scan_audio_devices()
    assert [device["id"] for device in devices] == ["auto", "default"]


def test_discovery_ignores_failed_inspection_and_preserves_other_inputs(monkeypatch):
    def inspect(command, **kwargs):
        if command == ["wpctl", "status"]:
            return subprocess.CompletedProcess(command, 0, STATUS)
        assert kwargs["timeout"] == 2.0
        if command == ["wpctl", "inspect", "64"]:
            return subprocess.CompletedProcess(command, 1, 'node.name = "stale"')
        assert command == ["wpctl", "inspect", "63"]
        return subprocess.CompletedProcess(command, 0, 'node.name = "usb.mic"')

    monkeypatch.setattr(subprocess, "run", inspect)
    assert resolve_mic("auto").alsa_device == "default"
    assert list_microphones() == [("usb.mic", "Arrow Lake cAVS Stereo Microphone")]


def test_auto_resolves_only_the_preferred_source(monkeypatch):
    run = Mock(
        side_effect=[
            subprocess.CompletedProcess([], 0, STATUS),
            subprocess.CompletedProcess([], 0, 'node.name = "internal.mic"'),
        ]
    )
    monkeypatch.setattr(subprocess, "run", run)
    assert resolve_mic("auto") == MicTarget("pipewire", "internal.mic", "Arrow Lake cAVS Digital Microphone")
    assert run.call_args.args[0] == ["wpctl", "inspect", "64"]


def test_explicit_microphone_selection_bypasses_discovery(monkeypatch):
    run = Mock()
    monkeypatch.setattr(subprocess, "run", run)
    assert resolve_mic("usb.mic") == MicTarget("pipewire", "usb.mic", "usb.mic")
    assert resolve_mic("default") == MicTarget("default", None, "default")
    assert resolve_mic("pipewire") == MicTarget("pipewire", None, "pipewire")
    run.assert_not_called()
