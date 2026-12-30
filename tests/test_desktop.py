from wispo.desktop import desktop_entry_text
from wispo.status import ICON_NAMES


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


def test_status_icon_changes_with_the_recording_state():
    assert ICON_NAMES["idle"] != ICON_NAMES["recording"]
    assert ICON_NAMES["recording"] != ICON_NAMES["processing"]


def test_desktop_identity_and_token_do_not_replace_wispo(tmp_path, monkeypatch):
    from wispo.desktop import (
        SERVICE_NAME,
        SERVICE_PATH,
        autostart_path,
        install_desktop_entry,
        set_autostart,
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
