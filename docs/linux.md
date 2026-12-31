# Wispo ASR v1 on Linux

[Home](../README.md) · [Settings](configuration.md) · [Command line](cli.md)

Use **one** installation method. Both install to `/opt/wispo-asr` and provide `/usr/bin/wispo-asr`. Remove the previous installation before switching methods. The two packages and a source checkout share the same user profile.

## Before you install

The release targets x86-64 Linux desktops. The reference environment is Ubuntu 26.04, GNOME and Wayland, with PipeWire, WirePlumber (`wpctl`), the ALSA PipeWire plugin and an XDG RemoteDesktop portal. Other desktops need equivalent keyboard and audio support. Temporary paste uses Wayland.

Download your chosen package and `SHA256SUMS` from the [same release](https://github.com/Master-Faraz/Wispo-ASR/releases). Choose the named Wispo package under **Assets**. GitHub's automatic **Source code (tar.gz)** archive lacks the compiled engine and bundled wheels. If packages are unavailable, use the [source instructions](../CONTRIBUTING.md#set-up-a-checkout).

Open a terminal in the folder containing the downloads.

```bash
uname -m
python3 --version
command -v wpctl
sha256sum --check --ignore-missing SHA256SUMS
```

Confirm that the architecture is `x86_64` and that the **exact file you intend to install** appears with `OK`. The option `--ignore-missing` lets you download just one package. If verification fails, stop and download the files again.

Wispo uses `wpctl` to discover microphones. On Ubuntu with PipeWire, check that `wireplumber` and `pipewire-alsa` are installed if the command is missing or the microphone list is empty.

## Debian package

The `.deb` is the APT package. It uses the distribution's Python 3.12 or later and system Python dependencies.

```bash
sudo apt update
sudo apt install ./wispo-asr_1.0.0_amd64.deb
```

For a later release, quit Wispo, verify the new file and run the install command with its new filename. Installing a local file does not add an APT repository.

## Tarball

The archive contains Python wheels built for **Python 3.14** on x86-64. Its installer checks the system Python minor version and verifies the wheels, then creates a private environment using the system GTK bindings. Prepare the system packages while online. On the reference Ubuntu desktop, run the following commands.

```bash
sudo apt update
sudo apt install python3.14-venv python3-gi python3-gi-cairo gir1.2-gtk-4.0 python3-pil wl-clipboard
unpack_dir=$(mktemp -d) &&
  tar -xzf wispo-asr-1.0.0-linux-x86_64.tar.gz -C "$unpack_dir" &&
  sudo "$unpack_dir/wispo-asr/install.sh"
```

The installer can run offline after the prerequisites are present. You can remove the temporary folder shown by `echo "$unpack_dir"` after installation. Both installation methods still need a first download for each missing [language pack](languages.md). If the installer reports a Python version mismatch, use the Debian package on a compatible system or build a tarball for your Python version.

## Launch and grant access

Open **Wispo ASR** from the application menu or run `wispo-asr` as your desktop user. Follow the [first-run guide](../README.md#try-your-first-dictation). **Skip setup** exits the guide. Dictation still needs a working language pack, microphone and shortcut.

Wispo uses two separate kinds of keyboard access.

| Access | Purpose | How to check |
| --- | --- | --- |
| Linux input events | Detect shortcut press and release across applications | The practice step reacts when you hold the shortcut. |
| Desktop portal | Send the finished text to the focused application | Click **Check access** and approve keyboard control. Then try a text editor. |

A practice result confirms that speech recognition worked. It stays inside Wispo even if the desktop denied permission to type elsewhere. The desktop may ask again if it cannot restore a previous session. A hidden startup can defer this prompt until the first insertion.

### Shortcut unavailable

Check whether the desktop account can read its keyboard event device. These checks list permissions without recording keystrokes.

```bash
id -nG
ls -l /dev/input/by-id/*-event-kbd /dev/input/event*
```

Some built-in keyboards have no `by-id` entry. If the relevant device belongs to the `input` group and the account lacks access, ask your administrator about device permissions.

**The `input` group grants broad access to input devices, including keystrokes, to processes running as your account.** Skip this step if your shortcut already works. On a personal Ubuntu system, if you accept that access, you can add your account to the group.

```bash
sudo usermod -aG input "$USER"
```

Sign out completely and sign back in for the change to apply. Run Wispo as your normal user. Uninstalling the app leaves group membership unchanged. If you added it solely for Wispo and no longer need it, use `sudo gpasswd -d "$USER" input` and sign out and back in again.

## Everyday use

- **Run in background** hides Settings while keeping the shortcut available. Reopen the app to show Settings, even on desktops without a tray icon.
- **Launch Wispo ASR on startup** creates a launcher for your desktop login. **Start in background** hides Settings on that launch. Both are off on a fresh profile.
- **Close** quits the app. From a terminal, use `wispo-asr service --quit` to stop a background instance.

## Troubleshooting

| Symptom | What to try |
| --- | --- |
| No response to the shortcut | Check input access above, then **General → Trigger → Reset**. Try **Right Ctrl** if the desktop already uses the combination. |
| No microphone level | Run `wpctl status`. Check the selected input and mute state. In **Audio**, click **Rescan**, choose an input and click **Test Mic**. |
| Quiet words disappear | Turn off **Filter quiet pauses during dictation**. If needed, try the **Quiet** detection preset with the microphone test. |
| A language is unavailable | Download it in **General → Language**. For **Auto-detect**, install at least one spoken language and select candidates. Check network connectivity and free space if verification fails. |
| Practice works but typing fails | Repeat **About → Run setup again → Check access**. Keep the target focused through insertion. Test in a plain text editor first. |
| Symbols appear on the wrong keys | The direct typing path uses a US keyboard map. Try a US layout when dictating. |
| Multiline or non-Latin text fails | Check `echo "$XDG_SESSION_TYPE"`, `command -v wl-copy wl-paste` and whether the target accepts Ctrl + V. Copy plain text first if Wispo cannot preserve the previous clipboard format. Some terminals use a different paste shortcut. |
| Only part of a phrase appeared | Inspect the destination before retrying. **Retry** sends the entire phrase. **Copy text** lets you paste it manually. |
| A source checkout opens instead of the package | Quit Wispo. Check the `Exec=` entry in `~/.local/share/applications/com.wispo.ASR.desktop`. If it points to the checkout, move that launcher aside, then open `/usr/bin/wispo-asr`. Toggle startup off and on to recreate its launcher. |

If the problem persists, check the last service messages. Replace the default state path if you set `XDG_STATE_HOME`.

```bash
wispo-asr --version
tail -n 60 "${XDG_STATE_HOME:-$HOME/.local/state}/wispo-asr/service.log"
```

Review logs for personal paths or device names before attaching excerpts to an [issue](https://github.com/Master-Faraz/Wispo-ASR/issues).

## Uninstall

Disable startup and quit Wispo first. Choose the command for your installation method. Both keep your [personal settings and downloads](configuration.md#files-and-privacy).

**Debian package**

```bash
sudo apt remove wispo-asr
```

**Tarball**

```bash
sudo /opt/wispo-asr/uninstall.sh
```

### Fresh start after an APT installation

For a complete reset, use the script from a [source checkout](../CONTRIBUTING.md). Run it as your desktop user. It invokes sudo only for APT. Preview the exact paths first.

```bash
python3 scripts/uninstall_apt.py --dry-run
```

**The next command permanently deletes the current user's settings, dictionary, language packs, logs, portal token, local launchers, icons and Wispo cache.** Back up anything you want to keep. The script also purges the package if installed. It can clear the shared profile even after APT has already removed the app.

```bash
python3 scripts/uninstall_apt.py --purge
```
