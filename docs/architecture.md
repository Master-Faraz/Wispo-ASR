# How Wispo ASR works

[Home](../README.md) · [Configuration](configuration.md) · [Contributing](../CONTRIBUTING.md)

Wispo ASR v1 uses a single desktop process for Settings, the global shortcut, the floating display and CPU recognition. The microphone opens for dictation, microphone tests and brief audio initialization. The active TinyASR model stays loaded between shortcut holds.

## One dictation

```mermaid
flowchart TD
    Press[Shortcut pressed] --> Capture[Capture 16 kHz mono audio]
    Capture --> Live{Live transcription enabled?}
    Live -->|Yes| Session[Feed new frames to a TinyASR session]
    Session -->|If drafts are enabled| HUD[Show a provisional draft]
    Session -->|Release| Finish[Finish the stream]
    Live -->|No| Buffer[Buffer 16-bit PCM in memory]
    Buffer -->|Release| File[Recognize the complete recording]
    Finish --> Final[Final text with optional TinyPar breaks]
    File --> Final
    Final --> Format[Optional spoken formatting and dictionary rules]
    Format --> Practice{Setup practice?}
    Practice -->|Yes| Preview[Show the result inside setup]
    Practice -->|No| Insert[Insert into the focused application]
    Insert -->|Reported failure| Retry[Offer recovery for 60 seconds]
```

**On press**, the listener starts a fresh recording. ALSA provides signed 16-bit mono audio at 16 kHz. The capture thread converts frames to floating point and queues up to 150 frames, about 4.5 seconds at the default 30 ms. When the queue fills, it drops the oldest frame to keep up. Sustained CPU overload can therefore lose audio.

**While held**, the listener drains available frames. With pause filtering enabled, the energy detector uses a high-pass measurement copy, a noise estimate and a small pre-roll buffer. Long quiet intervals can be represented by silence so the engine retains timing. A pause does not submit text to the editor.

**On release**, the listener stops capture, drains remaining frames and finishes recognition. The HUD starts hiding while decoding finishes. Insertion waits for the HUD to clear so typing targets the editor. A normal live session finishes the existing stream. Wispo does not transcribe the entire recording a second time. The final words or paragraph breaks can still differ from the draft.

## Recognition and memory

| Mode | During the hold | At release |
| --- | --- | --- |
| Live | Push fresh samples into one native session. Track committed words and a revisable draft. | Finish the session, collect the final text and free the session. |
| Process on release | Accumulate contiguous signed 16-bit PCM at roughly 32,000 bytes per second, about 1.92 MB per minute before overhead. | For recordings of at least 0.3 seconds, pass the audio to the native file API, drain results and free the file handle. |
| Automatic language detection | In live mode, buffer an initial speech sample for TinyLID. Choose one installed candidate and load its pack if needed. | A very short live recording can reach release before detection. The engine then recognizes the pending audio through the file path. |

The application resets the utterance buffer, detector state and pre-roll between recordings. The engine clears the pending samples and stream text. A fresh shortcut hold starts a new utterance. Process memory can stay above its initial level because the model remains resident and allocators can reuse memory.

When changing packs, the engine loads the replacement before freeing the previous recognizer. This can temporarily raise memory use. Automatic detection keeps the last used recognizer and the language detector resident. Disabling drafts only changes presentation. Quitting releases the engine and exits the process.

## Components

Paths below are relative to `src/wispo/`.

| Component | Responsibility |
| --- | --- |
| `cli.py`, `service.py`, `status.py` | Dispatch commands, coordinate the listener and GTK application, expose tray actions and handle single-instance requests over session D-Bus. |
| `settings.py`, `setup_flow.py`, `desktop.py` | Render GTK4 controls, reuse them during onboarding, save preferences and manage desktop launchers. |
| `hotkey/linux.py` | Match shortcut press and release across Linux input devices. Bare Super temporarily moves GNOME's overview binding aside. |
| `audio/sources.py`, `audio/capture.py`, `audio/vad.py` | Select the PipeWire input, read ALSA frames and measure speech activity. |
| `application.py`, `asr/factory.py`, `asr/tinyasr.py` | Own each recording, configure the CPU engine and call the native library through ctypes. |
| `asr/packs.py`, `models.py`, `pack_dialog.py` | Map language codes to shared files, verify compressed downloads and protect files in use from removal. |
| `hud.py`, `processing/formatting.py`, `processing/dictionary.py` | Display provisional text, convert supported spoken commands and replace matching final phrases. |
| `injection/portal.py`, `injection/keymap.py`, `injection/clipboard.py`, `recovery.py` | Manage keyboard permission, send text and offer explicit recovery after insertion failures. |
| `speed_dialog.py`, `thread_benchmark.py` | Run isolated benchmark workers, compare medians and apply the user's chosen thread count. |

## Desktop lifecycle

The packaged launcher sets `WISPO_ASR_PACKAGED=1` and loads code from `/opt/wispo-asr/src`. A source launch also registers per-user icons and a desktop entry. A second visible launch asks the service at `org.wispo.ASR.Service` to open Settings. A hidden launch leaves an existing instance alone.

GTK owns the windows. The listener runs on a worker thread and wakes on shortcut, shutdown or configuration events. Settings coalesces rapid changes over 300 ms, saves YAML by atomic replacement and queues a configuration update. The listener takes the latest pending configuration between recordings. It can apply thread changes without replacing the language pack.

On systems with logind sleep notifications, the listener discards an active recording on suspend, clears recovery, closes the portal and releases the engine. On resume it resets shortcut state and tries to reload a previously loaded model.

## Insertion, recovery and privacy

The desktop uses the XDG RemoteDesktop portal for keyboard events. Single-line text supported by the US key map is typed directly. Common typographic punctuation is normalized. Multiline text and other Unicode characters go through a temporary Wayland clipboard selection and one Ctrl + V.

Wispo attempts to preserve one supported representation of the old clipboard and avoids overwriting a newer copy. Unsupported clipboard formats can prevent paste. Clipboard managers may independently keep the text. A successful portal call cannot confirm that an editor accepted every character.

When insertion reports a failure, Wispo avoids automatic replay because the editor may already contain a prefix. The latest failed text is eligible for recovery in memory for 60 seconds. A retry consumes the armed phrase on the next shortcut release. Copying explicitly sends text to the clipboard. See [files and privacy](configuration.md#files-and-privacy) for the persistent data locations.
