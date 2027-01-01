# Command-line tools

[Home](../README.md) · [Language codes](languages.md) · [Configuration](configuration.md)

These examples use the installed `wispo-asr` command. In a [source checkout](../CONTRIBUTING.md#set-up-a-checkout), use `uv run wispo-asr` from the repository root. Run Wispo as your desktop user.

## Desktop controls

| Command | Result |
| --- | --- |
| `wispo-asr` or `wispo-asr settings` | Start the desktop app or show the running instance’s Settings window. |
| `wispo-asr service --background` | Start with Settings hidden. The process occupies the terminal. An existing instance stays as it is. |
| `wispo-asr service --quit` | Ask the running instance to quit. Returns a nonzero status if none is running. |
| `wispo-asr --version` | Print the version and release name. |
| `wispo-asr --help` | List commands. Use `transcribe --help`, `benchmark --help` or `download --help` after `wispo-asr` for details. |

## Download packs

```bash
wispo-asr download --list
wispo-asr download en
wispo-asr download es hi-Deva auto
```

The first command lists the built-in [language codes](languages.md#speech-pack-catalog) without downloading files. The second downloads English, the default when no code is given. The third downloads Spanish, Hindi in Devanagari and the TinyLID detector.

Wispo fetches missing files, including the shared voice detector and, when enabled, TinyPar. It prints the local path for each requested code and leaves your selected language unchanged. To use `auto`, install at least one speech pack as well.

## Dictate from the terminal

Quit the desktop app first so two listeners don't respond to the same shortcut. Both modes need a microphone, [keyboard device access](linux.md#shortcut-unavailable) and an installed language pack.

### Print text in the terminal

```bash
wispo-asr transcribe --key rightctrl --tinyasr-language en
```

Hold **Right Ctrl** to speak and release to print the final text. Live transcription also prints partial results. Print mode skips dictionary replacement. Omitting `--key` selects `leftctrl`. Other choices are `rightctrl`, `leftalt`, `rightalt`, `leftmeta`, `rightmeta` and `space`.

### Type into another app

```bash
wispo-asr transcribe --inject
```

Allow keyboard control and focus an editor. This mode uses your configured shortcut (initially **Ctrl + Super**) and ignores `--key`. It applies dictionary rules and sends the final phrase to the editor. The desktop recovery dialog is unavailable.

Release the shortcut before pressing **Ctrl + C** to exit. Interrupting a recording can still finalize the phrase and send it in injection mode.

## Benchmark a recording

Use the included English sample to test recognition without opening the microphone. The first benchmark processes the whole file. The second feeds chunks as quickly as the engine accepts them and measures the time to finish the stream.

```bash
wispo-asr download en
sample=/opt/wispo-asr/src/wispo/assets/library.wav
wispo-asr benchmark --tinyasr-language en --wav "$sample"
wispo-asr benchmark --tinyasr-language en --wav "$sample" --stream
```

For a checkout, set `sample=src/wispo/assets/library.wav`. For your own recording, supply a **16 kHz, 16-bit PCM WAV** file in mono or stereo and the matching language code. The benchmark prints the transcript to the terminal. It bypasses the desktop’s formatting, dictionary and text insertion.

| Output | Meaning |
| --- | --- |
| Model load | Time to initialize the engine. |
| Idle RAM, Model RAM, Peak RAM | Memory before loading, estimated increase after loading and peak process memory. |
| CPU utilization | Process CPU usage during inference. Multiple threads can produce a value above 100%. |
| Infer | Recognition time excluding model load. |
| RTF | Recognition time divided by audio duration. At 0.25, a four-second clip takes one second to process. |
| Stream finish | Time after the last chunk, included in **Infer**. Only shown with `--stream`. |

To compare CPU thread counts using paced audio, see [Test Speed](configuration.md#performance). For timings that include desktop insertion, click **Ready** after dictating into an editor.

## Try a configuration file

Both `transcribe` and `benchmark` accept `--config PATH` and `--tinyasr-language CODE`. An explicit file replaces your saved configuration for that command. Omitted fields use built-in defaults. The language flag overrides the file. Download any missing packs first.

```bash
wispo-asr benchmark --config /opt/wispo-asr/wispo.example.yaml \
  --wav /opt/wispo-asr/src/wispo/assets/library.wav
```
