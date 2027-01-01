# Settings and configuration

[Home](../README.md) · [Language packs](languages.md) · [Command line](cli.md)

Wispo saves changes automatically. The listener applies changes between dictations. If a change fails to save, check the message at the bottom of Settings.

## General

| Control | Fresh profile | Effect |
| --- | --- | --- |
| Theme | Light | The sun, moon and monitor icons select light, dark and system appearance. |
| Shortcut | Ctrl + Super | Hold the keys together to record. Use **Record shortcut** or a preset to change them. **Reset** restores Ctrl + Super. |
| Transcribe while holding shortcut | On | TinyASR works while you speak. With this off, it processes the complete recording on release. |
| Show draft text in floating HUD | On | Shows the latest draft when live transcription is active. Hiding it leaves live recognition running. |
| Smart text formatting | Off | Converts supported spoken commands in the final text. |
| Automatic paragraphs | On | Uses TinyPar to predict breaks in long dictations. Click **Enable** to download it if missing. |
| Spoken language | English | Choose a fixed language or [set up automatic detection](languages.md#automatic-detection). |
| Launch Wispo ASR on startup | Off | Starts Wispo at desktop login. |
| Start in background | Off | Hides Settings on login when automatic launch is enabled. Choose **Run in background** to hide it for the current session. |
| Inference CPU threads | 4 | Controls TinyASR's worker count. The slider is limited by the logical CPU count. |

If your shortcut conflicts with another application, try the **Right Ctrl** preset. The **Copilot Key** preset requires a keyboard that sends the corresponding event. Choosing Super by itself can temporarily change GNOME's overview key while Wispo runs.

### Paragraphs and spoken commands

For **Automatic paragraphs**, keep the shortcut held as you speak through several sentences. TinyPar predicts breaks in long text. A pause alone doesn't guarantee a break.

For explicit punctuation, enable **Smart text formatting**. Try these phrases in **Dictionary → Preview** with the matching language selected. During dictation, formatting uses the words the recognizer returns.

| Recognized phrase | Formatted text |
| --- | --- |
| ready question mark | Ready? |
| hello comma world full stop | Hello, world. |
| open bracket hello close bracket | (hello) |
| alex at example dot com | alex@example.com |
| नमस्ते अल्पविराम दुनिया पूर्ण विराम | नमस्ते, दुनिया। |
| hola coma mundo | Hola, mundo |

Say **new paragraph**, **नया पैराग्राफ** or **nuevo párrafo** between sentences for a paragraph break. This works independently of automatic paragraphs.

<details>
<summary>All spoken punctuation and paragraph commands</summary>

| Result | English | Hindi | Spanish |
| --- | --- | --- | --- |
| Paragraph break | new paragraph | नया पैराग्राफ, नया अनुच्छेद | nuevo párrafo, punto y aparte |
| Question mark | question mark | प्रश्न चिह्न, प्रश्न चिन्ह | signo de interrogación |
| Exclamation mark | exclamation point, exclamation mark | विस्मयादिबोधक चिह्न | signo de exclamación |
| Comma | comma | अल्पविराम | coma |
| Sentence ending | full stop, period | पूर्ण विराम | punto final |
| Opening parenthesis | open bracket, open parenthesis, open parentheses | कोष्ठक खोलें | abrir paréntesis |
| Closing parenthesis | close bracket, close parenthesis, close parentheses | कोष्ठक बंद करें | cerrar paréntesis |
| Colon | colon | — | — |
| Semicolon | semicolon | — | — |

</details>

### Performance

Expand **General → Performance** and choose **Test Speed**. The included English sample lasts about six seconds. For another language, choose **1 to 15 seconds** of local speech in a **16 kHz, 16-bit PCM WAV** file with one or two channels. Close CPU-heavy tasks and compare the same sample across runs.

| Result | What it measures | When to use it |
| --- | --- | --- |
| Full transcription | Time to recognize the complete sample | Live transcription off |
| Streaming finalization | Time to finish recognition after the last frame | Live transcription on |
| Total streaming CPU time | CPU seconds summed across the worker's threads | Comparing total CPU work |

The table reports medians over five rounds. Smaller values are better. For live dictation, start with the shortest finalization time. When two settings are close, choose the one with lower CPU time. Select a row and click **Use … threads** to apply it.

Click **Ready** in the footer to see how much RAM the desktop app is using. Wispo reports resident memory in MiB, including shared libraries. The **300–350 MB** desktop estimate varies by system and language pack. Switching models can temporarily raise memory use. With live transcription off, Wispo also keeps the current recording in memory until release.

After a successful dictation, **Ready** shows when recognition finished, when insertion started and when it finished, all measured from shortcut release. These timings and memory readings stay local.

## Audio

Choose a microphone under **Input Device**. **Auto-Detect Microphone** prefers a digital microphone when available. **PipeWire Session Default** follows the default audio route. Choose a named device to target one input. Click **Rescan** after connecting a new device, then **Test Mic** to check the level.

**Filter quiet pauses during dictation** is off by default. Enable it to use the detector during a shortcut hold. Try **Quiet**, **Balanced** or **Noisy**. Expand **Fine-tune detection** to adjust the speech threshold, trailing silence and high-pass filter. If the beginnings of words disappear, reduce the threshold or turn filtering off. The shortcut still determines when the dictation ends.

## Dictionary

Under **Add Rule**, enter the phrase as Wispo usually hears it and the replacement exactly as you want it typed. Click **Add** and try **Preview**. Each rule can be disabled or deleted.

Rules match whole words without regard to case. A longer phrase wins when two matches start at the same word. For example, `git hub` → `GitHub` and `git` → `Git` turn “git hub and git” into “GitHub and Git”. Use words separated by spaces for the phrase. Punctuation or a line break between words prevents a multiword match. The replacement may contain punctuation.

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

Wispo contacts Hugging Face to download missing language packs and supporting models. Once those files are installed, recognition, language detection, formatting and dictionary replacement all work offline. Wispo sends no telemetry and never uploads your audio, transcripts or dictionary.

The desktop app keeps no recording or transcript history. The local service log records events such as the start and end of a dictation. If insertion fails, the latest failed phrase stays in memory for [up to 60 seconds](linux.md#recover-a-dictation). Clipboard managers, receiving apps and terminal scrollback may retain text independently.

## YAML reference

Quit Wispo before editing `~/.config/wispo-asr/wispo.yaml`, then relaunch it. To experiment without editing your profile, use the [example file](../wispo.example.yaml) with the [CLI’s `--config` option](cli.md#try-a-configuration-file). Startup preferences live in the desktop autostart entry, outside YAML.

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
| `asr.tinyasr_language`, `asr.tinyasr_candidates` | Set the language to a [catalog code](languages.md#speech-pack-catalog) or `auto`. In automatic mode, an empty list allows all installed candidates. Use a list such as `[en, es]` to narrow the [detection candidates](languages.md#automatic-detection). |
| `asr.automatic_paragraphs` | Enables paragraph prediction when the TinyPar file is installed. |
| `streaming` | `tinyasr_live` processes speech during the hold. `preview` shows the live draft. `smart_formatting` enables spoken commands. |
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
