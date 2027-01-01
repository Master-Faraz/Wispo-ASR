# Reporting a security issue

Email the maintainer at [farazali9028@gmail.com](mailto:farazali9028@gmail.com) with **Wispo ASR security report** in the subject. Keep sensitive details out of public issues, pull requests and discussions.

Include the affected version or commit, installation method, Linux distribution, desktop session, steps to reproduce and potential impact. A minimal example with invented data is enough. Leave out real recordings, transcripts, dictionary entries, credentials and desktop permission tokens.

For ordinary installation or recognition problems, see the [Linux troubleshooting guide](docs/linux.md#troubleshooting) or [open a bug report](https://github.com/Master-Faraz/Wispo-ASR/issues/new/choose).

## Data to review before sharing diagnostics

Wispo reads keyboard events to detect the shortcut and asks the desktop portal for permission to send input. Its configuration may contain personal phrases. The local service log can include device names and file paths. The portal restore token is private. See [files and privacy](docs/configuration.md#files-and-privacy) for the locations.

Clipboard managers and the receiving application can keep inserted text. Use a temporary document and fictional phrases when reproducing an issue.
