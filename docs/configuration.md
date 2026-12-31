# Settings and configuration

[Home](../README.md) · [Language packs](languages.md) · [Command line](cli.md)

Wispo ASR saves settings automatically. Changes made during dictation apply between recordings. If a change fails, check the message at the bottom of Settings before trying again.

## General

| Control | Fresh profile | Effect |
| --- | --- | --- |
| Theme | Light | The sun, moon and monitor icons select light, dark and system appearance. |
| Shortcut | Ctrl + Super | Hold all keys to record. Release to finish. Use **Record shortcut**, a preset or **Reset**. |
| Transcribe while holding shortcut | On | TinyASR works while you speak. With this off, it processes the complete recording on release. |
| Show draft text in floating HUD | On | Shows the latest draft when live transcription is active. Hiding it leaves live recognition running. |
| Smart text formatting | Off | Converts supported spoken commands in the final text. |
| Automatic paragraphs | On | Downloads TinyPar with the language files and lets the engine add breaks in long dictations. |
| Spoken language | English | Choose a fixed language or [set up automatic detection](languages.md#automatic-detection). |
| Launch Wispo ASR on startup | Off | Launches Wispo when you log in to your desktop. Enable **Start in background** to keep Settings hidden. |
| Inference CPU threads | 4 | Controls TinyASR's worker count. The slider is limited by the logical CPU count. |

If your shortcut conflicts with another application, try the **Right Ctrl** preset. The **Copilot Key** preset requires a keyboard that sends the corresponding event. Choosing Super by itself can temporarily change GNOME's overview key while Wispo runs.

### Paragraphs and spoken commands

**Automatic paragraphs** uses TinyPar to find likely breaks in long text. To try it, hold the shortcut through two related paragraphs of more than 300 characters in total. Pause between ideas and release only at the end. A break is a prediction, so a pause alone does not guarantee one.

**Smart text formatting** gives you explicit commands in English, Hindi and Spanish. Turn it on to try these examples. The result depends on the words the recognizer returns.

| Recognized phrase | Formatted text |
| --- | --- |
| ready question mark | Ready? |
| hello comma world full stop | Hello, world. |
| open bracket hello close bracket | (hello) |
| alex at example dot com | alex@example.com |
| नमस्ते अल्पविराम दुनिया पूर्ण विराम | नमस्ते, दुनिया। |
| hola coma mundo | Hola, mundo |

Say **new paragraph**, **नया पैराग्राफ** or **nuevo párrafo** for a paragraph break with formatting enabled. Saying “new line” leaves those words in the text. Automatic paragraphs work independently of spoken commands.

### Performance

Expand **General → Performance** and choose **Test Speed**. The included sample is six seconds of English. For another language, choose **1 to 15 seconds** of local speech in a **16 kHz, 16-bit PCM WAV** file with one or two channels. Close CPU-heavy tasks and compare the same sample across runs.

| Result | What it measures | When to use it |
| --- | --- | --- |
| Full transcription | Time to recognize the complete sample | Live transcription off |
| Streaming finalization | Time to finish recognition after the last frame | Live transcription on |
| Total streaming CPU time | CPU seconds summed across the worker's threads | Comparing total CPU work |

The table reports medians over five rounds. Smaller values are better. For live dictation, start with the shortest finalization time. When two settings are close, choose the one with lower CPU time. Select a row and click **Use … threads** to apply it.

Click **Ready** in the footer after dictating into an editor. It shows resident memory and, when available, the time from shortcut release to recognition, insertion start and insertion finish. Slow insertion with fast recognition can depend on the destination or keyboard portal.

## Audio

Choose a microphone under **Input Device**. Click **Rescan** after connecting a new device. Use **Test Mic** to check your level, then stop the test before dictating.

**Filter quiet pauses during dictation** is off by default. Enable it to use the detector during a shortcut hold. Try **Quiet**, **Balanced** or **Noisy**, then adjust detection if needed. If the beginnings of words disappear, reduce the threshold or turn filtering off. The shortcut still determines when the dictation ends.

## Dictionary

Under **Add Rule**, enter the phrase as Wispo usually hears it and the replacement exactly as you want it typed. Click **Add** and try **Preview**. Each rule can be disabled or deleted.

Rules match whole words without regard to case. A longer phrase wins when two matches start at the same word. For example, `git hub` → `GitHub` and `git` → `Git` turn “git hub and git” into “GitHub and Git”. Use words separated by spaces for the phrase. Punctuation between words prevents a multiword match. The replacement may contain punctuation.

Formatting runs before dictionary replacement. Drafts can therefore differ from the inserted text. With **Auto-detect**, the typed preview has no speech sample to identify a language. Select a fixed language to preview spoken commands.

### Back up or transfer rules

Choose **Dictionary → Rules → Export** to save all rules, including disabled ones, to a local UTF-8 JSON file. **Import** merges a local `.json` file into the dictionary. It keeps existing rules when phrases match regardless of case. To change an existing replacement, enter the same phrase and the new replacement under **Add Rule** and click **Add**.

An exported file looks like this.

```json
[
  {"phrase": "git hub", "replacement": "GitHub", "enabled": true},
  {"phrase": "project code", "replacement": "PX-42", "enabled": false}
]
```

An export can contain personal names and work terms. Keep it private. Profile removal leaves separately saved exports in place outside Wispo's folders.

## Files and privacy

The packaged and source versions share these paths. An absolute XDG environment variable replaces the corresponding default base folder.

| Default path | Base | Contents |
| --- | --- | --- |
| `~/.config/wispo-asr/wispo.yaml` | `XDG_CONFIG_HOME` | Preferences, setup status and dictionary |
| `~/.config/autostart/com.wispo.ASR.desktop` | `XDG_CONFIG_HOME` | Startup command, present when enabled |
| `~/.local/share/wispo-asr/models/tinyasr/` | `XDG_DATA_HOME` | Speech packs and shared models |
| `~/.local/state/wispo-asr/service.log` | `XDG_STATE_HOME` | Diagnostic log, rotated at 1 MiB with up to three backups |
| `~/.local/state/wispo-asr/portal-restore-token` | `XDG_STATE_HOME` | Desktop permission token, if provided by the portal |

Keep the restore token private. The settings file may contain names or other personal dictionary entries. Back it up before a profile reset. A fresh installation with an existing profile can skip onboarding. Use **About → Run setup again** to reopen it.

The desktop app stores no recording or transcript history. Failed insertions can be recovered briefly in memory. Clipboard history, receiving apps and terminal scrollback have their own retention behavior.

## YAML reference

For manual changes, quit Wispo first, edit the user file and relaunch. The repository's [example](../wispo.example.yaml) is a starting point. Wispo reads the file in the user configuration folder by default. The CLI also accepts a custom file for [transcription and benchmarking](cli.md).

The following example shows the defaults after finishing setup.

```yaml
theme: light
setup_complete: true
audio:
  sample_rate: 16000
  channels: 1
  frame_ms: 30
  device: auto
asr:
  threads: 4
  tinyasr_language: en
  tinyasr_candidates: []
  automatic_paragraphs: true
streaming:
  tinyasr_live: true
  preview: true
  smart_formatting: false
vad:
  filter_pauses: false
  rms_threshold: 0.015
  noise_multiplier: 4.0
  hangover_ms: 700
  preroll_ms: 300
  highpass_hz: 100.0
hotkey:
  keys: [ctrl, super]
dictionary: []
```

| Field | Meaning |
| --- | --- |
| `theme`, `setup_complete` | Choose `light`, `dark` or `system`. A fresh desktop profile starts the guide. Set `setup_complete` to `false` to show it again. |
| `audio.sample_rate`, `audio.channels`, `audio.frame_ms` | TinyASR requires 16,000 Hz mono. Frame length is in milliseconds. |
| `audio.device` | `auto` prefers a detected microphone via `wpctl`. `default` uses ALSA's default. `pipewire` uses its ALSA plugin. A specific PipeWire node name targets that input. |
| `asr.threads` | Positive integer. Benchmark before increasing it. |
| `asr.tinyasr_language`, `asr.tinyasr_candidates` | A [catalog code](languages.md#speech-pack-catalog) or `auto`. In automatic mode an empty list allows all installed detection candidates. Use a list such as `[en, es]` to narrow them. |
| `asr.automatic_paragraphs` | Enables paragraph prediction when the TinyPar file is installed. |
| `streaming` | The three switches correspond to live transcription, HUD drafts and smart formatting. |
| `vad.filter_pauses` | Applies the energy detector to held dictation. Separate from TinyASR's shared voice detector. |
| `vad.rms_threshold`, `vad.noise_multiplier` | Speech must exceed both the absolute level and the learned background level times the multiplier. |
| `vad.hangover_ms`, `vad.preroll_ms` | How long detection stays active after speech and how much earlier audio to retain before speech starts. |
| `vad.highpass_hz` | Filters the detector's measurement copy. The original audio goes to TinyASR. |
| `hotkey.keys` | Simultaneous keys. For example, `[rightctrl]` or `[ctrl, super, space]`. |
| `dictionary` | A list of rules. Each needs `phrase` and `replacement`. The optional `enabled` flag defaults to true. |

To add a rule by hand, replace `dictionary: []` with this block.

```yaml
dictionary:
  - phrase: git hub
    replacement: GitHub
    enabled: true
```
