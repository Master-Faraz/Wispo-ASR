# Wispo ASR architecture

[Home](../README.md) · [Execution flow](execution-flow.md) · [Contributing](../CONTRIBUTING.md)

Wispo is a Linux desktop application with a GTK 4 interface and a local CPU recognizer. The desktop service owns the global shortcut and coordinates one dictation at a time. The speech engine accepts audio samples and returns text. It has no dependency on the keyboard, desktop portal or destination editor.

Use this page to find the component responsible for a behavior. For a breakpoint-by-breakpoint walkthrough, follow [one shortcut press through the code](execution-flow.md#press-and-capture).

## Component map

Solid arrows show data flow and dotted arrows show control signals. The service coordinates both the recording and the delivery of its result.

```mermaid
flowchart TB
    Keys["Linux shortcut listener"] -.->|Press and release| Service["Desktop service"]
    Config["GTK Settings and setup"] -.->|Preferences| Service
    Service -.->|Start and stop| App["TranscriptionApp"]
    Mic["ALSA capture"] -->|Audio frames| App
    App <-->|Samples and text| ASR["TinyASR on CPU"]
    Models["Installed models"] --> ASR
    App -->|Draft and level| HUD["Floating preview"]
    App -->|Formatted result| Route["Service routes final text"]
    Route -->|Practice| Setup["Setup preview"]
    Route -->|Dictation| Insert["Dictionary and portal"]
    Insert -->|Key events or paste| Editor["Focused application"]
    Insert -->|Error| Recovery["In-memory recovery"]
```

## Where the code lives

Paths are relative to [src/wispo/](../src/wispo/). The [contributor guide](../CONTRIBUTING.md#repository-map) covers the rest of the repository.

| Responsibility | Source | Boundary |
| --- | --- | --- |
| Entry and command routing | [`__main__.py`](../src/wispo/__main__.py), [cli.py](../src/wispo/cli.py) | Set the process name and dispatch desktop, download, transcription and benchmark commands. |
| Service and desktop integration | [service.py](../src/wispo/service.py), [status.py](../src/wispo/status.py), [desktop.py](../src/wispo/desktop.py) | Coordinate the listener, session bus, tray actions, launchers and login preferences. |
| User interface | [settings.py](../src/wispo/settings.py), [setup_flow.py](../src/wispo/setup_flow.py), [hud.py](../src/wispo/hud.py) | Manage controls, setup practice and the floating display. |
| Preferences and files | [config.py](../src/wispo/config.py), [paths.py](../src/wispo/paths.py) | Validate settings, replace the YAML file atomically and resolve per-user paths. |
| Shortcut detection | [hotkey/linux.py](../src/wispo/hotkey/linux.py) | Read input events and maintain the state of the configured keys. |
| Audio | [audio/sources.py](../src/wispo/audio/sources.py), [capture.py](../src/wispo/audio/capture.py), [vad.py](../src/wispo/audio/vad.py), [buffer.py](../src/wispo/audio/buffer.py) | Select a device, capture samples and optionally filter quiet pauses. |
| Recognition | [application.py](../src/wispo/application.py), [asr/factory.py](../src/wispo/asr/factory.py), [asr/tinyasr.py](../src/wispo/asr/tinyasr.py) | Manage each recording and call the native TinyASR C API through `ctypes`. |
| Language packs | [asr/packs.py](../src/wispo/asr/packs.py), [models.py](../src/wispo/models.py), [pack_dialog.py](../src/wispo/pack_dialog.py) | Map language codes to shared files, download missing models and protect files in use. |
| Final text | [processing/formatting.py](../src/wispo/processing/formatting.py), [dictionary.py](../src/wispo/processing/dictionary.py), [dictionary_io.py](../src/wispo/processing/dictionary_io.py) | Convert spoken commands, replace phrases and exchange rules as JSON. |
| Delivery | [injection/portal.py](../src/wispo/injection/portal.py), [keymap.py](../src/wispo/injection/keymap.py), [clipboard.py](../src/wispo/injection/clipboard.py), [recovery.py](../src/wispo/recovery.py) | Send text through the desktop portal and handle failed insertions. |
| Measurements | [metrics.py](../src/wispo/metrics.py), [speed_dialog.py](../src/wispo/speed_dialog.py), [thread_benchmark.py](../src/wispo/thread_benchmark.py) | Read process metrics and compare recognition timings across thread counts. |

## Threads and ownership

The desktop service runs in one process. Keeping blocking input and recognition work off the GTK thread lets the interface respond while the user speaks.

| Owner | Responsibilities | Communication |
| --- | --- | --- |
| GTK main loop | Windows, setup, autosave, HUD drawing and recovery dialog | Sends complete configuration snapshots to the listener. GTK callbacks run through GLib. |
| `wispo-listen` | Recording lifecycle, active recognizer, dictionary and keyboard portal session | Waits on `wakeup` while idle. Checks shortcut state between microphone reads. |
| `wispo-chord` | Reads matching Linux input devices | Updates the `held` event. A matching press wakes the listener. |
| `wispo-capture` | Reads ALSA while capture is active | Enqueues audio frames for the consumer. The microphone test uses its own capture instance. |
| `wispo-status` | Owns `org.wispo.ASR.Service` on the session bus and handles tray requests | Routes open and quit requests to the desktop service. |

Model downloads run on background threads. **Test Speed** starts separate Python worker processes and receives timings or an error. The regular dictation listener stays in the desktop process.

### Three different keyboard responsibilities

- **Detecting the shortcut.** `HoldChord` reads key-down and key-up events from accessible Linux input devices. The alternate [GlobalShortcuts client](../src/wispo/hotkey/portal.py) is outside the desktop service’s active path.
- **Recording a new shortcut.** Settings uses `capture_chord()` to collect a combination and save its key names.
- **Typing the result.** `PortalKeyboard` requests keyboard control through the XDG RemoteDesktop portal. A working shortcut can coexist with denied insertion permission. See [Linux access checks](linux.md#launch-and-grant-access).

## Audio and model lifetime

The capture thread converts signed 16-bit mono PCM at 16 kHz to floating-point frames. At the default 30 ms per frame, the 150-frame queue holds 4.5 seconds. If it fills, capture drops the oldest queued frame. This bounds the queue but can lose words under sustained load.

| Resource | Lifetime |
| --- | --- |
| Live recognition session | One dictation. The engine maintains committed words and a revisable draft. Hiding drafts leaves recognition running. |
| Deferred PCM buffer | One dictation with live recognition disabled. It grows by about 1.92 MB per minute of buffered audio before overhead. |
| Speech model | Reused across holds. A replacement loads before the old recognizer is freed, which can briefly increase RAM use. |
| TinyLID and TinyPar | TinyLID selects a language in automatic mode. TinyPar can revise paragraph breaks at finalization. Both use separately downloaded files. |
| Failed phrase | The latest detected insertion failure is available in memory for up to 60 seconds. |

The optional energy detector measures a high-pass copy of the audio. A short pre-roll preserves speech just before the detector crosses its threshold. TinyASR also uses a shared Silero voice detector. These are separate stages.

## Storage and privacy

The model downloader fetches compressed files from a pinned Hugging Face revision, verifies them against the catalog and moves each extracted file into place. Installed language packs work offline. Several [language choices](languages.md#speech-pack-catalog) can share a single file.

Settings, dictionary rules, downloaded models, a rotating diagnostic log and an optional portal restore token have separate [storage locations](configuration.md#files-and-privacy). The desktop app keeps no audio or transcript history. A temporary clipboard paste can be retained by clipboard managers. The destination app controls what happens to inserted text.

## Other entry points

`wispo-asr transcribe` runs its own microphone loop. Print mode uses `HoldKey`. With `--inject`, it uses the configured `HoldChord` and the portal. The desktop setup, floating display and recovery dialog belong to the service.

`wispo-asr benchmark` feeds a WAV directly to the engine. A successful [benchmark](cli.md#benchmark-a-recording) verifies the model and recognition path independently of microphone capture, shortcut handling and insertion.
