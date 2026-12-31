import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from wispo.desktop import autostart_path, desktop_entry_text, read_autostart, set_autostart
from wispo.status import ICON_NAMES


@pytest.mark.skipif(not Path("/proc/self/comm").exists(), reason="Requires Linux procfs")
def test_launcher_sets_linux_process_name():
    # Observe the name in a child so the test runner keeps its own name.
    probe = (
        "from pathlib import Path\n"
        "from wispo.__main__ import main\n"
        "main()\n"
        "print(Path('/proc/self/comm').read_text().strip())"
    )
    output = subprocess.check_output([sys.executable, "-c", probe, "--version"], text=True)
    assert output.splitlines()[-1] == "Wispo ASR"


def test_desktop_entry_starts_the_background_service():
    text = desktop_entry_text("/project/.venv/bin/python", "/project")
    assert "Exec=/project/.venv/bin/python -m wispo" in text
    assert "Terminal=false" in text
    assert "Name=Wispo ASR" in text
    assert "StartupWMClass=com.wispo.ASR" in text


def test_desktop_entry_can_use_the_packaged_launcher():
    text = desktop_entry_text(
        "/usr/bin/python3",
        "/opt/wispo-asr",
        command="/usr/bin/wispo-asr",
    )

    assert "Exec=/usr/bin/wispo-asr" in text
    assert "-m wispo" not in text


@pytest.mark.parametrize("packaged", [True, False])
def test_startup_mode_round_trip(tmp_path, monkeypatch, packaged):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setenv("WISPO_ASR_PACKAGED", "1" if packaged else "")
    monkeypatch.setattr("sys.executable", "/my project/bin/python")
    command = "/usr/bin/wispo-asr" if packaged else '"/my project/bin/python" -m wispo'
    assert read_autostart() == (False, False)
    set_autostart(True, background=True)
    assert f"Exec={command} service --background" in autostart_path().read_text().splitlines()
    assert read_autostart() == (True, True)
    set_autostart(True)
    assert f"Exec={command}" in autostart_path().read_text().splitlines()
    assert read_autostart() == (True, False)
    set_autostart(False)
    assert read_autostart() == (False, False)


def test_background_startup_never_reopens_running_settings(monkeypatch):
    from wispo.cli import main

    monkeypatch.setenv("WISPO_ASR_PACKAGED", "1")
    with (
        patch("wispo.service._configure_log"),
        patch("wispo.service._already_running", side_effect=[False, True, True]),
        patch("wispo.service._run", return_value=0) as start,
        patch("wispo.service._call") as call,
    ):
        assert main(["service", "--background"]) == 0
        assert main(["service", "--background"]) == 0
        start.assert_called_once_with(background=True)
        call.assert_not_called()
        assert main([]) == 0
        call.assert_called_once_with("OpenSettings")


def test_status_icon_changes_with_the_recording_state():
    assert ICON_NAMES["idle"] != ICON_NAMES["recording"]
    assert ICON_NAMES["recording"] != ICON_NAMES["processing"]


def test_desktop_identity_and_token_do_not_replace_wispo(tmp_path, monkeypatch):
    from wispo.desktop import (
        SERVICE_NAME,
        SERVICE_PATH,
        install_desktop_entry,
    )
    from wispo.injection.portal import PortalKeyboard

    for kind in ("DATA", "CONFIG", "STATE"):
        monkeypatch.setenv(f"XDG_{kind}_HOME", str(tmp_path / kind))
    folder = tmp_path / "DATA/applications"
    folder.mkdir(parents=True)
    legacy = folder / "wispo.desktop"
    legacy.write_text("old launcher")
    monkeypatch.setattr("wispo.desktop.install_icons", lambda root: None)
    assert install_desktop_entry("/bin/python", "/src").name == "com.wispo.ASR.desktop"
    assert legacy.read_text() == "old launcher"
    assert SERVICE_NAME == "org.wispo.ASR.Service"
    assert SERVICE_PATH == "/org/wispo/ASR/Service"
    set_autostart(True)
    assert autostart_path() == tmp_path / "CONFIG/autostart/com.wispo.ASR.desktop"
    assert "Name=Wispo ASR" in autostart_path().read_text()
    set_autostart(False)
    assert not autostart_path().exists()
    keyboard = PortalKeyboard()
    keyboard._save_token("test")
    assert keyboard.token_path == tmp_path / "STATE/wispo-asr/portal-restore-token"
    assert keyboard.token_path.stat().st_mode & 0o777 == 0o600
