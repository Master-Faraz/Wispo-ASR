# Changelog

## 1.0.1 (unreleased)

- Update the source lockfile and offline archive to NumPy 2.6.0, Pillow 13.0.0 and PyYAML 6.0.5. The archive installer now generates icons with the bundled Pillow. The Debian package continues to use distribution libraries.
- Test on Ubuntu 24.04 and 26.04 with uv 0.14.0 and pytest 9.2.0.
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
