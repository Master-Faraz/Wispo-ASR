# How Wispo ASR works

[Home](../README.md) · [Configuration](configuration.md) · [Contributing](../CONTRIBUTING.md)

Wispo runs the GTK 4 interface and a dictation listener in one desktop process. A keyboard listener watches Linux input events. The dictation listener coordinates audio capture, TinyASR and text insertion. The active speech model stays in memory between recordings.

## One dictation

```mermaid
flowchart TD
    Press[Hold shortcut] --> Mic[Capture 16 kHz mono audio]
    Mic --> Mode{Live transcription?}
    Mode -->|Yes| Stream[Feed frames to TinyASR]
    Stream -->|Optional| Draft[Display a live draft]
    Stream -->|Release| Finish[Finish the stream]
    Mode -->|No| Buffer[Buffer audio in memory]
    Buffer -->|Release| Decode[Recognize the recording]
    Finish --> Text[Apply spoken formatting and dictionary rules]
    Decode --> Text
    Text --> Practice{Setup practice?}
    Practice -->|Yes| Preview[Show the result inside Wispo]
    Practice -->|No| Insert[Send text to the focused app]
    Insert -->|Insertion error| Recovery[Offer retry or copy]
```

### Capture

`hotkey/linux.py` identifies keyboards through `/proc/bus/input/devices` and watches matching event devices. When the configured keys are held together, `application.py` starts a recording. The microphone can also open briefly during audio initialization and for **Test Mic**.

`audio/sources.py` resolves the selected microphone. `audio/capture.py` reads signed 16-bit mono PCM through ALSA at 16 kHz and converts it to floating-point samples. The queue holds 150 frames, or 4.5 seconds at the default 30 ms per frame. If the listener falls behind, the capture thread drops the oldest queued frame.

Optional pause filtering uses `audio/vad.py` to measure speech energy against a fixed threshold and a learned noise floor. Wispo keeps a short buffer of preceding audio and can pass silence through long pauses to preserve timing. The shortcut release ends the dictation.

### Recognition

`asr/factory.py` creates the CPU engine. `asr/tinyasr.py` calls the native TinyASR library through Python’s `ctypes`. On release, Wispo stops capture and drains the remaining frames before finishing recognition.

| Mode | While the shortcut is held | On release |
| --- | --- | --- |
| Live transcription | Feed new samples to a native session. Track committed words and a provisional draft. | Finish the session and collect the final text. The native engine can revise earlier text, including paragraph breaks. |
| Process on release | Store 16-bit PCM in memory, about 1.92 MB per minute before overhead. | Pass at least 0.3 seconds of buffered audio to the native file API. Shorter buffers produce no text. |

Hiding the floating draft leaves live recognition running. **Auto-detect** uses TinyLID to choose one installed candidate per dictation. In live mode, Wispo buffers the first frames until it can detect speech. If the shortcut is released before a session starts, the engine can process the pending audio through the file API.

Wispo resets the recording buffer, detector state and draft between holds. When switching packs, it loads the replacement before freeing the old recognizer, so memory use can rise temporarily. In automatic mode the last recognizer and TinyLID stay loaded.

### Formatting and insertion

TinyPar can add paragraph breaks during recognition. Wispo then applies optional spoken commands in `processing/formatting.py` and dictionary replacements in `processing/dictionary.py`. Setup practice displays the result inside Wispo. Regular dictation waits for the floating display to hide before typing.

`injection/portal.py` requests keyboard control through the XDG RemoteDesktop portal. The insertion method depends on the text.

- For a single line supported by the US keyboard map, `injection/keymap.py` converts text to key events. It normalizes characters such as curly quotes and long dashes.
- For multiline text or other Unicode characters, `injection/clipboard.py` places the phrase on the Wayland clipboard and sends Ctrl + V once. It tries to restore one supported format of the original clipboard if Wispo still owns the selection.

A portal response cannot confirm what the editor received. An error may occur after part of the phrase was typed. `recovery.py` holds the latest failed text for up to 60 seconds and waits for the user to [choose a recovery action](linux.md#recover-a-dictation).

## Desktop lifecycle

- **Launch.** The packaged launcher sets `WISPO_ASR_PACKAGED=1` and loads code from `/opt/wispo-asr/src`. A source launch registers a per-user desktop entry and icons. The service uses `org.wispo.ASR.Service` on the session bus. A second visible launch asks the existing instance to show Settings.
- **Settings.** `settings.py` groups changes over 300 ms, writes YAML by atomic replacement and queues an update. The listener applies the latest pending configuration between recordings. Thread changes can reuse the loaded model.
- **Downloads.** `asr/packs.py` maps language codes to shared files. `models.py` checks each compressed download against the catalog, extracts it and moves it into the [model directory](configuration.md#files-and-privacy). `pack_dialog.py` prevents removal of files needed by saved or selected settings.
- **Suspend.** When logind reports suspend, the listener discards an active recording, clears recovery, closes the portal and releases the engine. On resume it resets the shortcut and attempts to reload the previous model.
- **Speed tests.** `speed_dialog.py` starts separate `thread_benchmark.py` workers. Each worker measures a local WAV and returns timings or an error. Settings displays medians over five rounds.
