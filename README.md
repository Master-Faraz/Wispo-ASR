<p align="center">
  <img src="src/wispo/assets/logo.png" alt="" width="92" />
</p>

# Wispo ASR v1

**Hold a shortcut, speak, and release to type.** Wispo turns your speech into text in the focused app. It runs TinyASR on your CPU and works offline once you've downloaded a language pack.

**Available now for Linux.** The macOS and Windows apps are under development.

[Releases](https://github.com/Master-Faraz/Wispo-ASR/releases) · [Build from source](CONTRIBUTING.md#set-up-a-checkout) · [Supported languages](docs/languages.md) · [Report an issue](https://github.com/Master-Faraz/Wispo-ASR/issues)

## Install on Linux

The first stable release is **1.0.0** for x86-64 Linux. The instructions below target Ubuntu 26.04 with GNOME on Wayland. You'll need a microphone, a keyboard accessible to your account and a desktop portal that allows keyboard input.

Look for `wispo-asr_1.0.0_amd64.deb` and `SHA256SUMS` under **Assets** on the [Releases page](https://github.com/Master-Faraz/Wispo-ASR/releases). If the files aren't listed, [build from source](CONTRIBUTING.md#set-up-a-checkout).

Download both files from the same release. In the download directory, verify the package first.

```bash
sha256sum --check --ignore-missing SHA256SUMS
```

Continue only if the output includes `wispo-asr_1.0.0_amd64.deb: OK`.

```bash
sudo apt install ./wispo-asr_1.0.0_amd64.deb
wispo-asr
```

Both packages include the CPU engine and work without a compiler or GPU. See the [Linux guide](docs/linux.md) for the bundled Python environment, permissions, troubleshooting and removal.

## Try your first dictation

1. **Choose a language.** English is selected initially. Click **Continue** to download the missing files, including automatic paragraph support. The first English download is about 34 MiB.
2. **Check your microphone.** Click **Test Mic**, speak and watch the level meter. Choose a different input if needed.
3. **Practice.** Click **Check access** and allow keyboard input if prompted. Hold **Ctrl + Super** together, say a short sentence, then release. Super is often marked with the Windows logo. Your practice text stays inside Wispo. Click **Finish**.
4. **Dictate in an app.** Select **Run in background**, place the cursor in a text editor and repeat the shortcut. The floating display shows a draft while you speak. Wispo sends the finished text on release.

**Closing the window quits Wispo.** To reopen a background session, launch Wispo ASR from the app menu. To repeat the guide, go to **About → Run setup again**.

## Make it yours

| Goal | Where to go |
| --- | --- |
| Choose a shortcut | **General → Trigger → Record shortcut**. Reset restores Ctrl + Super. |
| Hide live drafts | Turn off **Show draft text in floating HUD**. Live recognition can stay on. |
| Use less CPU while speaking | Turn off **Transcribe while holding shortcut**. Recognition runs after release. |
| Dictate in multiple languages | Download the packs, choose **Auto-detect** and select the languages you speak. |
| Write punctuation by voice | Enable **Smart text formatting** for English, Hindi or Spanish. Try “ready question mark” in English. |
| Correct a name every time | In **Dictionary**, add a rule like `git hub` → `GitHub` and try it in **Preview**. |
| Start silently at login | In **General → System**, enable **Launch Wispo ASR on startup**, then **Start in background**. |
| Compare CPU settings | Open **General → Performance → Test Speed**. Click **Ready** to see the last dictation's actual timings. |
| Change appearance | Use the sun, moon or monitor icon for light, dark or system theme. |

Settings save automatically. The [configuration guide](docs/configuration.md) explains the defaults, microphone controls and performance results.

## Privacy and recovery

Wispo downloads selected model files from Hugging Face and keeps them on disk. Speech recognition runs locally. The desktop app keeps no recording or transcript history. The active model stays in memory between dictations so the next one can start quickly.

- Wispo reads keyboard events to detect your shortcut and requests desktop permission to type into other apps. See [how keyboard access works](docs/linux.md#launch-and-grant-access).
- The microphone can activate briefly during startup, during a microphone test and while you hold the shortcut.
- Multiline text and many writing systems use a temporary clipboard paste. Clipboard managers may retain it.
- If insertion fails, Wispo offers the latest failed phrase for **60 seconds** in memory. Check the editor for partial text before choosing **Retry**. Focus the destination and tap the shortcut once to resend the whole phrase. You can also choose **Copy text** or **Dismiss**.
- The terminal transcription and benchmark commands print text to the terminal. Keep this in mind when sharing output.

## Documentation

- [Linux installation, permissions, troubleshooting and removal](docs/linux.md)
- [Language packs, writing systems and automatic detection](docs/languages.md)
- [Settings, formatting, performance and local storage](docs/configuration.md)
- [Command-line tools and benchmarks](docs/cli.md)
- [How dictation works](docs/architecture.md)
- [Build from source, run tests and create release packages](CONTRIBUTING.md)

## Credits and license

Wispo ASR's source code is available under the [MIT License](LICENSE). The [TinyASR runtime](https://github.com/dkaraush/tinyasr#license) and [TinyASR speech models](https://huggingface.co/TelegramMessenger/TinyASR#license) use Apache 2.0. TinyASR uses Silero VAD for voice detection. The packages include the runtime license in `native/build/TinyASR-LICENSE`. Bundled Python dependencies retain their own licenses.
