<p align="center">
  <img src="src/wispo/assets/logo.png" alt="" width="88" />
</p>

# Wispo ASR

Wispo ASR is a **privacy-first, offline voice typing app for Linux**. Hold **Ctrl + Super** or any key combination you like, speak, then release the keys to insert the finished text at your cursor.

Wispo runs [TinyASR](https://github.com/dkaraush/tinyasr) on your CPU. Once installed, Wispo only needs internet access to download language packs and supporting models. You can start the app, dictate and switch between installed languages entirely offline.

[Install](#install-on-linux) · [Build from source](CONTRIBUTING.md#set-up-a-checkout) · [Troubleshooting](docs/linux.md#troubleshooting) · [Report an issue](https://github.com/Master-Faraz/Wispo-ASR/issues)

## Features

- **Local processing, no telemetry.** Wispo never uploads your audio or transcripts. The desktop app keeps no recording or transcript history.
- **Lightweight CPU recognition.** Allow about **300–350 MB of RAM** for the desktop app. Actual usage varies with the model, recording length and system. No GPU is required.
- **Live drafts.** See your words in a floating preview as you speak, or let Wispo process the recording when you release the shortcut.
- **Multilingual dictation.** Choose from [94 language, regional and writing-system options](docs/languages.md) across 37 packs. Auto-detect picks one of your selected languages for each dictation.
- **Spoken punctuation and automatic paragraphs.** Say punctuation commands in English, Hindi or Spanish. Wispo can also add paragraph breaks to long dictations.
- **Custom dictionary.** Correct names and recurring phrases, preview the result and transfer your rules between computers with JSON import and export.
- **Dictation recovery.** If Wispo detects an insertion error, you have up to 60 seconds to [retry or copy the phrase](docs/linux.md#recover-a-dictation).

## Install on Linux

Choose **one** [v1.0.0 package](https://github.com/Master-Faraz/Wispo-ASR/releases/tag/v1.0.0) for **x86-64 Linux**. The commands below are for Ubuntu 26.04 with GNOME on Wayland. Run them in the folder where you saved the download.

### Debian package (.deb)

Download [wispo-asr_1.0.0_amd64.deb](https://github.com/Master-Faraz/Wispo-ASR/releases/download/v1.0.0/wispo-asr_1.0.0_amd64.deb). APT installs the Python dependencies.

```bash
sudo apt install ./wispo-asr_1.0.0_amd64.deb
```

### Linux archive (.tar.gz)

Download [wispo-asr-1.0.0-linux-x86_64.tar.gz](https://github.com/Master-Faraz/Wispo-ASR/releases/download/v1.0.0/wispo-asr-1.0.0-linux-x86_64.tar.gz). This archive includes Python dependencies and requires **Python 3.14** as the system `python3`. Extract the archive in a folder without an existing `wispo-asr/` directory.

```bash
sudo apt install python3.14-venv python3-gi python3-gi-cairo gir1.2-gtk-4.0 python3-pil wl-clipboard
tar -xzf wispo-asr-1.0.0-linux-x86_64.tar.gz
sudo ./wispo-asr/install.sh
```

### Launch

Open **Wispo ASR** from the applications menu or run this command as your desktop user.

```bash
wispo-asr
```

Both packages include the speech engine. Setup downloads the models you choose. See the [Linux guide](docs/linux.md) for audio requirements, keyboard permissions and removal.

## Try your first dictation

1. Choose your spoken language and click **Continue**. The default English setup downloads about 34 MiB.
2. Choose a microphone, click **Test Mic** and speak. When the meter moves, click **Continue**.
3. Click **Check access** and allow keyboard input if prompted. Hold **Ctrl + Super**, say a sentence and release. Super is usually the Windows key. Your practice text appears inside Wispo. Click **Finish**.
4. Select **Run in background**. Click in a text editor, hold the shortcut and speak again. Release the keys and keep the editor focused while Wispo inserts the text.

![Wispo displaying a live draft and the Listening indicator over a document](public/Transcription.png)

**Closing the window quits Wispo.** To reopen Settings while Wispo runs in the background, launch it again. To repeat setup, choose **About → Run setup again**.

## Customize dictation

| To do this | Open |
| --- | --- |
| Use a different shortcut | **General → Trigger → Record shortcut**. The screenshot shows the Copilot preset. **Reset** restores Ctrl + Super. |
| Start quietly at login | **General → System**. Enable **Launch Wispo ASR on startup**, then **Start in background**. |
| Tune the microphone | **Audio → Level & Detection**. Test your input and try the Quiet, Balanced or Noisy presets for pause filtering. |
| Type “Ready?” by saying “ready question mark” | **General → Behavior → Smart text formatting** with English selected. |
| Replace `git hub` with `GitHub` | **Dictionary → Add Rule**. Check the result in **Preview**. |
| Compare CPU thread counts | **General → Performance → Test Speed**. Click **Ready** after dictating to see [memory use and insertion timings](docs/configuration.md#performance). |

![Wispo’s General tab with shortcut presets, transcription options, language selection and startup controls](public/GUI.png)

## Privacy

Wispo downloads models from Hugging Face and stores them [on your computer](docs/configuration.md#files-and-privacy). Recognition, language detection and text formatting all run locally. Wispo sends no usage analytics.

The microphone can open briefly during startup, when testing your input and while dictating. Wispo reads keyboard events to detect the shortcut and uses the desktop portal to type into the focused app.

Multiline text and some characters use a temporary Wayland clipboard paste. Clipboard managers may retain that text. The app you dictate into may save or sync it according to its own settings.

## Documentation

| Guide | Topics |
| --- | --- |
| [Linux](docs/linux.md) | Permissions, troubleshooting, upgrades and removal |
| [Languages](docs/languages.md) | Pack sizes, language codes and automatic detection |
| [Settings](docs/configuration.md) | Microphone, formatting, dictionary, CPU settings and local files |
| [Command line](docs/cli.md) | Downloads, terminal dictation and WAV benchmarks |
| [Architecture](docs/architecture.md) | Component diagram, source files, threads and model lifetime |
| [Execution flow](docs/execution-flow.md) | Follow a shortcut press through the code and find where to debug a symptom |
| [Contributing](CONTRIBUTING.md) | Source builds, tests and packaging |

See the [changelog](CHANGELOG.md) for release history. To report a security issue privately, follow the [security policy](SECURITY.md).

## License and credits

Wispo ASR is available under the [MIT License](LICENSE). The release packages include the [TinyASR runtime](https://github.com/dkaraush/tinyasr) and its Apache 2.0 license in `native/build/TinyASR-LICENSE`. Wispo downloads [TinyASR models](https://huggingface.co/TelegramMessenger/TinyASR) from Hugging Face.
