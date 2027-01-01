# Execution flow

[Architecture](architecture.md) · [Linux troubleshooting](linux.md#troubleshooting) · [Contributing](../CONTRIBUTING.md)

This walkthrough follows the **desktop service** from launch to a completed dictation. For a quick debugging pass, start with [the symptom table](#debugging-by-symptom). For the terminal commands, see [other entry points](architecture.md#other-entry-points).

## Startup and model loading

1. The `wispo-asr` entry point calls [`__main__.py`](../src/wispo/__main__.py) → `main()`. It sets the Linux process name and delegates to [cli.py](../src/wispo/cli.py) → `main()`. With no arguments, the dispatcher calls [service.py](../src/wispo/service.py) → `main([])`.
2. `service.main()` configures the log and checks the session bus. If another instance owns the service name, a visible launch sends `OpenSettings` and returns. Otherwise, a source launch registers a desktop entry and the service enters `_run()`.
3. `_run()` starts [StatusIcon](../src/wispo/status.py), constructs [SettingsApp](../src/wispo/settings.py) and [FloatingPillHUD](../src/wispo/hud.py), starts the `wispo-listen` thread and enters GTK’s event loop. The GTK `on_activate()` callback builds the window. The listener and GTK can initialize concurrently.
4. `_listen()` loads the configuration and creates [TranscriptionApp](../src/wispo/application.py). Its constructor calls [create_engine()](../src/wispo/asr/factory.py) and [resolve_mic()](../src/wispo/audio/sources.py). It prepares capture, the energy detector and the pre-roll buffer.
5. `TranscriptionApp.load_model(warmup=True)` calls [TinyASREngine.start()](../src/wispo/asr/tinyasr.py). The engine binds `libtinyasr.so` and calls `_load_pack()`. On the first warm-up, `warmup()` runs half a second of silence through `finalize()`. The app’s `_prime_audio()` briefly opens the microphone, reads, stops and drains it.
6. When the model is ready, a visible launch outside setup requests portal access. A background launch can defer that request until insertion. The listener constructs [HoldChord](../src/wispo/hotkey/linux.py), shares its wakeup event and calls `start()`.

**Missing model on first launch.** The listener handles a failed initial load and keeps Settings available. The recording branch requires `app.engine.loaded`. Seeing `ready` in the service log confirms the listener reached its loop, but the selected model may still need downloading.

### First download

[SetupFlow.advance()](../src/wispo/setup_flow.py) checks the language and missing files. [SettingsApp._download_tiny_pack()](../src/wispo/settings.py) starts a worker through `_run_download()`. The worker calls [download_model()](../src/wispo/models.py) → `_download_files()`. Progress and completion return to GTK through `_idle()`.

On success the completion callback schedules a save. Setup’s `_language_ready()` flushes pending edits and advances to the microphone step. A newly installed pack can trigger a [listener reload](#changing-settings) even when the language code stayed the same.

## Press and capture

This diagram follows a normal hold with an installed, fixed language. Dashed arrows between the shortcut and listener represent changes to shared events. The shortcut thread never calls the recognizer directly.

```mermaid
sequenceDiagram
    participant K as HoldChord
    participant L as Service listener
    participant A as TranscriptionApp
    participant C as AudioCapture
    participant E as TinyASREngine
    K-->>L: Set held and wakeup
    L->>A: start_recording()
    A->>E: Reuse or load model
    A->>C: start()
    loop While held
        L->>A: read_once(force_speech=True)
        A->>C: read() and drain()
        C-->>A: Audio frames
        alt Live
            A->>E: transcribe_chunk()
            E-->>A: Updated text if available
            A-->>L: Optional Partial for HUD
        else Deferred recognition
            A->>A: Append PCM to buffer
        end
    end
    K-->>L: Clear held
    L->>A: stop_recording()
    A->>C: stop() and drain()
    A->>A: Process remaining frames
    alt Live
        A->>E: finish_stream()
    else Buffered audio at least 0.3 seconds
        A->>E: finalize(audio)
    end
    E-->>A: Recognized text
    A-->>L: Final text after optional formatting
```

1. [HoldChord.start()](../src/wispo/hotkey/linux.py) opens readable keyboard devices and starts `_loop()`. The loop ignores repeated key events and updates `_down`. When `chord_satisfied()` finds a pressed key from every configured group, it sets `held` and `wakeup`. For Ctrl + Super, either side of each modifier counts.
2. [service._listen()](../src/wispo/service.py) wakes and checks `app.engine.loaded` and `hold.held.is_set()`. An armed retry takes priority. During setup, recording is allowed only when a practice trial is active.
3. On the first iteration, [TranscriptionApp.start_recording()](../src/wispo/application.py) ensures the model is warm, calls `_reset_utterance()`, reads the live-mode setting and starts capture. The listener changes the tray state and calls `hud.start_listening()`.
4. [AudioCapture.start()](../src/wispo/audio/capture.py) opens ALSA and starts `_capture_loop()` on the capture thread. The reader fills a frame, converts it to floating point and puts it in the queue.
5. Each listener iteration calls `read_once(force_speech=True, transcribe=live)`. The app takes one frame with `read()`, collects queued frames with `drain()` and calculates the level. The desktop path calls `_held_frames()`. A pause cannot submit a phrase to the editor.

### While the keys are down

With pause filtering enabled, `_held_frames()` calls [EnergyVad.process()](../src/wispo/audio/vad.py) on each frame. [AudioRing](../src/wispo/audio/buffer.py) retains recent quiet samples. When speech resumes, Wispo includes that pre-roll. During a long pause it can send zeros for older frames to preserve timing.

[TranscriptionApp._on_speech()](../src/wispo/application.py) then chooses the recognition path.

| Mode | Where to follow the audio | What the user sees |
| --- | --- | --- |
| Live | [TinyASREngine.transcribe_chunk()](../src/wispo/asr/tinyasr.py) creates a native session as needed and calls `tinyasr_session_push`. `_events()` handles commit, replacement and partial events. | If text changed, the app can return a `Partial`. With previews enabled, the listener calls [FloatingPillHUD.set_preview()](../src/wispo/hud.py). GTK’s `_on_tick()` updates the label. |
| On release | Samples are converted to signed 16-bit PCM and appended to `_pcm`. | The level meter can move without a draft. Recognition starts after release. |

**Automatic detection.** Before a live session exists, `_buffer_for_detection()` collects an initial sample. `_recognition_language()` runs TinyLID against the installed candidates and loads the selected pack if necessary. A short hold can end before detection. In that case `finish_stream()` passes pending audio to `finalize()`. Deferred mode performs detection inside `finalize()` too.

## Release and insertion

Releasing a required key clears `held`. The listener observes the change after its current read or recognition call. It records the release time and calls `hud.finish(wait_hide=False)`. GTK can hide the overlay while the listener finishes decoding.

1. [TranscriptionApp.stop_recording()](../src/wispo/application.py) stops capture before draining the remaining frames. It feeds those frames through the same hold path and calls `_finish_utterance()` when audio was accepted.
2. Live mode calls `finish_stream()`. Deferred mode calls `finalize()` for at least 0.3 seconds of buffered audio. TinyPar can revise paragraph boundaries. If enabled, [format_spoken()](../src/wispo/processing/formatting.py) uses the detected or configured language.
3. `stop_recording()` releases per-recording engine state and resets the buffers in a `finally` block. The model stays loaded. [service._can_insert()](../src/wispo/service.py) waits for the HUD’s ready event and checks shutdown and suspend signals.
4. A practice result goes through [DictionaryProcessor.process()](../src/wispo/processing/dictionary.py) to `SetupFlow.preview()`. Leaving setup during decoding cannot redirect that phrase to an editor. Regular dictation calls [cli._inject_final()](../src/wispo/cli.py), which skips empty results and applies dictionary rules before insertion.

```mermaid
flowchart TD
    Gate{"Safe to continue?"} -->|Suspending or quitting| Drop["Discard result"]
    Gate -->|Yes| Trial{"Practice recording?"}
    Trial -->|Yes| Practice["Dictionary and setup preview"]
    Trial -->|Regular dictation| Final["cli._inject_final()"]
    Final -->|Empty or blank marker| Skip["Skip insertion"]
    Final -->|Text| Dict["DictionaryProcessor.process()"]
    Dict --> Portal["PortalKeyboard.insert()"]
    Portal -->|US key map| Direct["Send key events"]
    Portal -->|Multiline or other Unicode| Paste["Temporary clipboard paste"]
    Direct --> Outcome{"Insertion error?"}
    Paste --> Outcome
    Outcome -->|No| Timings["Update last_timings"]
    Outcome -->|Yes| Offer["Recovery.offer()"]
```

[PortalKeyboard.insert()](../src/wispo/injection/portal.py) opens the keyboard session if needed. For direct typing, `_do_insert()` iterates [key_events()](../src/wispo/injection/keymap.py) and sends keycodes with `_notify()`. For a newline or a character that triggers `needs_paste()`, [paste_text()](../src/wispo/injection/clipboard.py) snapshots a supported clipboard format, publishes the phrase, invokes `_paste_shortcut()` once and attempts to restore the previous selection if Wispo still owns it.

### Failed insertion and retry

An exception during insertion invokes the listener’s `recover()` callback. [Recovery.offer()](../src/wispo/recovery.py) stores the processed phrase in memory with a 60-second deadline. A partial delivery is possible, so Wispo waits for an explicit action.

**Retry** calls `_arm()`. On the next shortcut press the listener reads `armed_version()` and skips microphone capture. On release it calls `take_retry()` and passes the stored phrase to `_inject_final()` without a dictionary. This prevents a second replacement pass. **Copy text** and **Dismiss** clear the recovery copy after a successful copy or dismissal.

## Changing settings

[SettingsApp._schedule_save()](../src/wispo/settings.py) resets a 300 ms timer. `_autosave()` calls `_save_settings()`, which writes changed preferences through [save_user_settings()](../src/wispo/config.py). Startup preferences use [set_autostart()](../src/wispo/desktop.py) separately.

The `request_reload()` callback in [service._run()](../src/wispo/service.py) queues a full configuration and wakes the listener. Between recordings, `_listen()` drains the queue and uses the newest snapshot. It updates the dictionary, detector, input device, shortcut and engine as needed.

[TranscriptionApp.reload_model()](../src/wispo/application.py) can change the thread count or paragraph setting on the current recognizer. When a new engine is needed, it starts and warms the replacement before closing the previous one. A failed reload can call `SettingsApp.restore_settings()` to reconcile the affected controls.

## Suspend, background and quit

- **Suspend.** The logind `PrepareForSleep` callback sets `sleep_event` and wakes the listener. It clears recovery, discards an active recording, closes the portal, releases the engine and resets the shortcut. On resume it resets the shortcut again and attempts to reload a previously active model.
- **Run in background.** `SettingsApp._on_run_in_background()` flushes pending edits and hides the window. The listener stays active.
- **Close.** `_on_window_close_request()` calls `_on_quit_clicked()`. The service’s `request_quit()` sets `stop_event` and wakes the listener. The listener’s `finally` block discards unfinished audio and releases resources. `_run()` waits for the worker and closes the status icon and HUD.

## Debugging by symptom

| Symptom | First checks | Related tests under `tests/` |
| --- | --- | --- |
| Shortcut does nothing | Check `HoldChord.start()`, `chord_satisfied()`, `held` and `app.engine.loaded`. | `test_shortcut.py`, `test_setup_flow.py` |
| Wrong microphone or silence | Inspect `resolve_mic()`, `AudioCapture.start()` and `_capture_loop()`. Test the selected input in Settings. | `test_sources.py`, `test_audio.py` |
| Meter moves but drafts are missing | Check live mode, preview, TinyLID buffering and `set_preview()`. | `test_hud.py`, `test_tinyasr.py` |
| Words disappear on release | Inspect the last `drain()`, `_held_frames()` and `_finish_utterance()`. | `test_dictation_runtime.py`, `test_tinyasr.py` |
| Draft and inserted text differ | Check native replacement events, `format_spoken()` and dictionary rules in order. | `test_formatting.py`, `test_dictionary.py` |
| Practice succeeds but insertion fails | Check `_can_insert()`, portal permission, key layout and `needs_paste()`. | `test_keymap.py`, `test_unicode_paste.py`, `test_recovery.py` |
| A setting reverts | Follow `_save_settings()`, the reload queue and `restore_settings()`. | `test_autosave.py`, `test_settings_save.py` |

For timing problems, click **Ready** after a successful insertion. Compare recognition finish, insertion start and insertion finish. These offsets start when the listener observes release. Use [service log events](linux.md#troubleshooting) and synthetic phrases for diagnostics. Keep audio, text and portal tokens out of logs.
