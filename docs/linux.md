# Wispo ASR on Linux

[Home](../README.md) · [Settings](configuration.md) · [Command line](cli.md)

## Choose a package

The v1.0.0 packages target x86-64 Linux. The commands below assume Ubuntu 26.04 with GNOME on Wayland. Both methods install to `/opt/wispo-asr` and provide `/usr/bin/wispo-asr`. Choose one and run its commands from your download folder.

### Debian package

Download [wispo-asr_1.0.0_amd64.deb](https://github.com/Master-Faraz/Wispo-ASR/releases/download/v1.0.0/wispo-asr_1.0.0_amd64.deb). This package uses your distribution’s Python 3.12 or later. APT resolves the dependencies.

```bash
sudo apt install ./wispo-asr_1.0.0_amd64.deb
```

### Tarball

Download [wispo-asr-1.0.0-linux-x86_64.tar.gz](https://github.com/Master-Faraz/Wispo-ASR/releases/download/v1.0.0/wispo-asr-1.0.0-linux-x86_64.tar.gz). GitHub’s **Source code (tar.gz)** download requires a [source build](../CONTRIBUTING.md#set-up-a-checkout).

Check that `python3 --version` reports **3.14.x**. The installer creates a private environment from bundled Python wheels and uses your system’s GTK 4 bindings. Start in a folder without an existing `wispo-asr/` directory.

```bash
sudo apt install python3.14-venv python3-gi python3-gi-cairo gir1.2-gtk-4.0 python3-pil wl-clipboard
tar -xzf wispo-asr-1.0.0-linux-x86_64.tar.gz
sudo ./wispo-asr/install.sh
```

Once the system dependencies are installed, the archive installer can run offline. Both packages need network access to download missing [language files](languages.md).

### Audio requirements

Wispo uses WirePlumber’s `wpctl` to find microphones and ALSA to capture audio from PipeWire. If microphone discovery fails on v1.0.0, a missing `wpctl` can prevent the listener from starting. On Ubuntu, install missing audio components and restart Wispo.

```bash
sudo apt install wireplumber pipewire-alsa
```

## Launch and grant access

Launch **Wispo ASR** from the application menu or run `wispo-asr` as your desktop user. Follow the [first-run steps](../README.md#try-your-first-dictation). If you skipped setup, reopen it under **About → Run setup again**.

Wispo needs two kinds of keyboard access. Use the practice step to tell which one needs attention.

| What happens | What to check |
| --- | --- |
| Holding the shortcut does nothing | Wispo reads key presses and releases from Linux input devices. Check [device permissions](#shortcut-unavailable) and try **General → Trigger → Right Ctrl**. |
| Practice text appears, but nothing reaches your editor | Practice stays inside Wispo. Click **Check access** to request keyboard control through the XDG RemoteDesktop portal. Allow the request, finish setup and try a plain text editor. |

Your desktop may prompt again if it cannot restore the previous permission. When Wispo starts in the background, the prompt may appear on the first insertion.

### Shortcut unavailable

If the shortcut already works, skip this section. To inspect the device permissions and your group membership, run the following commands.

```bash
id -nG
ls -l /dev/input/event*
```

On a managed machine, ask your administrator about keyboard access. On a personal system where the keyboard device belongs to the `input` group, adding your account to that group is one option.

**Membership in the [input group](https://wiki.archlinux.org/title/Users_and_groups#Group_list) can let other programs running as your user read keystrokes across applications.** Only use this command if you accept that access.

```bash
sudo usermod -aG input "$USER"
```

Sign out completely, sign back in and restart Wispo. Uninstalling Wispo leaves group membership unchanged. If you joined solely for Wispo, you can remove that membership with `sudo gpasswd -d "$USER" input` and sign out and back in.

## Recover a dictation

If Wispo reports an insertion failure, check your editor for partial text first. The desktop app keeps the latest failed phrase in memory for up to **60 seconds**.

- **Retry** sends the whole phrase again. Click it, focus the destination and tap your dictation shortcut once.
- **Copy text** puts the phrase on the clipboard so you can paste it yourself. Clipboard history may retain it.
- **Dismiss** discards the recovery copy.

Wispo cannot tell whether the receiving application accepted every character. A missing or incomplete phrase may have no recovery prompt.

## Troubleshooting

| Symptom | What to try |
| --- | --- |
| The shortcut stops working after closing Settings | Relaunch Wispo and choose **Run in background**. Closing the window quits the service. |
| The microphone meter stays flat | Check the input and mute state with `wpctl status`. Open **Audio → Rescan**, choose a microphone and click **Test Mic**. |
| Soft words disappear | Turn off **Filter quiet pauses during dictation**. If you want filtering, try the **Quiet** preset. |
| Auto-detect has no choices | Download a spoken language first. The detector needs at least one installed speech pack. See [automatic detection](languages.md#automatic-detection). |
| The wrong symbols appear | Direct typing uses a US keyboard map. Try a US input layout. |
| Accents, non-Latin text or paragraph breaks fail | Check that `echo "$XDG_SESSION_TYPE"` prints `wayland`, that `command -v wl-copy wl-paste` finds both tools and that the destination accepts Ctrl + V. Try copying plain text first if the clipboard contains an unsupported format. |
| The app menu opens a source checkout | Quit Wispo. Inspect `Exec=` in `~/.local/share/applications/com.wispo.ASR.desktop`. Move that file aside if it points to the checkout, then launch `/usr/bin/wispo-asr`. Recreate any startup entry from Settings. |

For an [issue report](https://github.com/Master-Faraz/Wispo-ASR/issues), include your desktop, session type, installation method and the steps that reproduce the problem. Review log excerpts for personal paths and device names before sharing them.

```bash
wispo-asr --version
tail -n 60 "${XDG_STATE_HOME:-$HOME/.local/state}/wispo-asr/service.log"
```

## Upgrade

To upgrade the Debian package, quit Wispo, download the new file and repeat the APT install command with its new filename. Installing a local package does not add an APT repository. To upgrade an archive installation, uninstall the old copy first and follow the new archive’s instructions.

## Uninstall

Before switching package formats or removing Wispo, turn off **General → System → Launch Wispo ASR on startup** while the app is still open. Close Settings to quit or run `wispo-asr service --quit` from a terminal. Then use the command for your installation. Both methods keep your [settings, dictionary and models](configuration.md#files-and-privacy).

**Debian package**

```bash
sudo apt remove wispo-asr
```

**Linux archive**

```bash
sudo /opt/wispo-asr/uninstall.sh
```

### Reset an APT installation

For a full reset, run this preview as your desktop user from a [source checkout](../CONTRIBUTING.md#set-up-a-checkout).

```bash
python3 scripts/uninstall_apt.py --dry-run
```

Review the paths and back up anything you want to keep. Running `python3 scripts/uninstall_apt.py --purge` permanently removes the listed user data, including the dictionary, downloads, logs and portal token. It also purges the APT package if installed. Source builds share that profile.
