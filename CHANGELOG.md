# Changelog

## Unreleased

- Fall back to the default ALSA input when automatic microphone discovery cannot run or times out. Keep the default choices available in Settings.
- Include both README screenshots in new Debian packages and Linux archives.
- Add a contributor guide to the source tree, architecture and execution flow, alongside issue forms and automated Linux checks.

## [1.0.0](https://github.com/Master-Faraz/Wispo-ASR/releases/tag/v1.0.0)

First stable Linux release.

- Dictate with a configurable push-to-talk shortcut using TinyASR on the CPU.
- Choose live drafts or recognition on release, with 94 language, regional and writing-system options across 37 speech packs.
- Use automatic language detection, automatic paragraph breaks, spoken punctuation and custom dictionary rules.
- Test the microphone, compare CPU thread counts and recover a failed insertion from the desktop app.
- Install on x86-64 Linux from a Debian package or a compressed archive.

The published packages include the process-name change from [810bf19](https://github.com/Master-Faraz/Wispo-ASR/commit/810bf193edeecb7b0633ea5dc965697347dd1f7f). The source at the original v1.0.0 tag predates that change.
