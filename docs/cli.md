# Command-line tools

[Home](../README.md) · [Language codes](languages.md) · [Configuration](configuration.md)

The commands below use an installed copy of Wispo ASR. From a [source checkout](../CONTRIBUTING.md), prefix each command with `uv run`. Run desktop commands as the user signed into the graphical session.

## Desktop controls

| Command | Result |
| --- | --- |
| `wispo-asr` | Start Wispo and show Settings, or bring the existing window forward. |
| `wispo-asr settings` | Open the same Settings window. |
| `wispo-asr service --background` | Start with Settings hidden. The process still occupies the terminal. An existing instance stays as it is. |
| `wispo-asr service --quit` | Ask the running desktop instance to exit. Returns a nonzero status if none is running. |
| `wispo-asr --version` | Print the application version and release name. |
| `wispo-asr --help` | List commands. Use `wispo-asr benchmark --help` for benchmark options. |

## Download packs

```bash
wispo-asr download --list
wispo-asr download en
wispo-asr download es hi-Deva auto
```

`--list` prints the built-in catalog without downloading anything. With no codes, `download` selects English. A download fetches missing files, including the shared voice detector and, if automatic paragraphs are enabled, TinyPar. The special code `auto` adds TinyLID. Install at least one spoken language too. Download commands print local paths and leave the active language unchanged.

## Dictate from the terminal

Quit the desktop instance before testing the microphone or shortcut in a separate process. Choose one example at a time. Release the shortcut before pressing **Ctrl + C** to exit. Interrupting an active recording can still finalize and send the phrase in injection mode.

```bash
wispo-asr transcribe
wispo-asr transcribe --key rightctrl --tinyasr-language en
wispo-asr transcribe --inject
```

- **Print mode** uses **Left Ctrl** by default. Accepted `--key` values are `leftctrl`, `rightctrl`, `leftalt`, `rightalt`, `leftmeta`, `rightmeta` and `space`. Live mode prints partial results. Release prints the final phrase before dictionary replacement.
- **Injection mode** uses the configured desktop shortcut, initially **Ctrl + Super**. Approve keyboard access and focus an editor before dictating. The command applies dictionary rules and sends the result to the editor. It has no desktop recovery dialog.
- **Both modes** use the saved configuration unless overridden. The microphone, shortcut and insertion paths still require the relevant [desktop access](linux.md#launch-and-grant-access).

## Benchmark a recording

Use a 16 kHz, 16-bit PCM WAV file, mono or stereo. The following examples use the bundled English sample in an installed copy. Download English first.

```bash
sample=/opt/wispo-asr/src/wispo/assets/library.wav
wispo-asr benchmark --tinyasr-language en --wav "$sample"
wispo-asr benchmark --tinyasr-language en --wav "$sample" --stream
```

In a checkout, use `sample=src/wispo/assets/library.wav`. For another language, supply an appropriate local WAV and its [language code](languages.md#speech-pack-catalog).

| Output | Interpretation |
| --- | --- |
| Model load | Time to initialize the recognition engine. |
| Idle RAM, model RAM, peak RAM | Process memory before loading, estimated increase after loading and peak usage. Shared libraries and allocator behavior affect these readings. |
| CPU utilization | Process CPU usage during inference. Multiple threads can produce a value above 100%. |
| Infer | Elapsed recognition time, excluding initial model load. |
| RTF | Inference seconds divided by audio seconds. For example, 0.25 means a four-second clip took about one second to process. |
| Stream finish | With `--stream`, time spent finalizing after the last chunk. This is included in the inference time. |

The CLI feeds WAV chunks as fast as the engine accepts them and prints the transcript. It never inserts benchmark text. For paced playback, repeated measurements and a choice of thread counts, use [Test Speed](configuration.md#performance). To measure actual desktop insertion, click **Ready** after a dictation.

## Try settings without changing the desktop profile

Both `transcribe` and `benchmark` accept `--config PATH` and `--tinyasr-language CODE`. A file supplies the configuration for that process, with defaults for omitted fields. The language flag overrides the file. Neither option downloads missing packs.

```bash
wispo-asr benchmark --config /opt/wispo-asr/wispo.example.yaml \
  --wav /opt/wispo-asr/src/wispo/assets/library.wav
```
