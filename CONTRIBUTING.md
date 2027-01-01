# Contributing to Wispo ASR

[Home](README.md) · [Architecture](docs/architecture.md) · [Configuration](docs/configuration.md) · [Command line](docs/cli.md)

For a packaged installation, see [Install on Linux](README.md#install-on-linux). The steps below are for building and testing the Linux app on Ubuntu 26.04 with GNOME on Wayland.

## Set up a checkout

Install [uv](https://docs.astral.sh/uv/) first. Wispo requires Python 3.12 or later. This checkout pins Python 3.14 for development. Use the system interpreter so the GTK bindings match Python.

```bash
sudo apt update
sudo apt install git python3 python3-gi python3-gi-cairo gir1.2-gtk-4.0 \
  libasound2t64 pipewire-alsa wireplumber wl-clipboard
git clone https://github.com/Master-Faraz/Wispo-ASR.git
cd Wispo-ASR
uv sync --locked --python /usr/bin/python3
uv run wispo-asr --version
```

You can list languages and run most tests before building TinyASR. To work on dictation, complete the next step and check [keyboard and desktop access](docs/linux.md#launch-and-grant-access).

## Build the speech engine

The build script requires Git, a linker and a Rust compiler with 2024 edition support.

```bash
sudo apt install build-essential rustc
bash scripts/build_tinyasr.sh
```

The script fetches a pinned TinyASR revision and compiles its C API. It writes `libtinyasr.so` and `TinyASR-LICENSE` to `native/build/`. Rebuild after changing the native revision or compiler flags. Language packs download separately.

## Run the desktop app

```bash
uv run wispo-asr
```

Follow the [first-run guide](README.md#try-your-first-dictation). A checkout shares the desktop service, settings, models and logs with an installed package. Quit the installed instance first to run your checkout’s code. A source launch also creates a per-user launcher and icons that can take precedence over the system launcher.

### Use a temporary profile

To test first launch, run the following in a separate shell after quitting Wispo. These directories isolate preferences, downloads, launchers, logs and cache. The desktop bus, input devices and clipboard are still shared.

```bash
profile=$(mktemp -d)
echo "$profile"
export XDG_CONFIG_HOME="$profile/config"
export XDG_DATA_HOME="$profile/data"
export XDG_STATE_HOME="$profile/state"
export XDG_CACHE_HOME="$profile/cache"
uv run wispo-asr
```

Quit Wispo and exit that shell to return to your usual profile. The temporary directory remains at the printed path until you remove it.

## Run tests

Run these commands from the repository root. The download prepares English, the shared voice detector and TinyLID for the native tests. Your selected language stays unchanged.

```bash
uv run wispo-asr download en auto
uv run pytest -q -rs
```

Review the skipped-test summary. Native tests can skip when the library or models are missing. The HUD test requires a GTK display. In a headless shell, use a virtual display or run `uv run pytest -q -rs -k 'not hud'` to exclude that test.

To compare whole-file and streaming recognition, use the same bundled sample for both [benchmarks](docs/cli.md#benchmark-a-recording).

```bash
sample=src/wispo/assets/library.wav
uv run wispo-asr benchmark --tinyasr-language en --wav "$sample"
uv run wispo-asr benchmark --tinyasr-language en --wav "$sample" --stream
```

## Build release packages

Build on x86-64 Linux with the native build tools above. The packaging script uses system Python with Pillow, `dpkg-deb`, `tar` and `uv`. It downloads pinned Python wheels for the build host’s Python minor version. The v1.0.0 archive uses Python 3.14.

```bash
sudo apt install dpkg-dev python3-pil
bash scripts/package.sh
```

The script rebuilds TinyASR if either native file is missing or the native build script is newer than the library. It replaces matching files in `dist/`. For version 1.0.0 it produces the following files.

| Output | Contents |
| --- | --- |
| `wispo-asr_1.0.0_amd64.deb` | APT package using system Python dependencies |
| `wispo-asr-1.0.0-linux-x86_64.tar.gz` | Application, Python wheels, installer and uninstaller |
| `SHA256SUMS` | Digests of both packages |

Both formats include the CPU runtime and license, documentation, screenshots, sample configuration and sample WAV. Speech packs stay outside the packages.

### Release checks

1. Align the versions in `pyproject.toml`, `src/wispo/__init__.py` and `packaging/deb/control`. Run `uv lock` after changing project metadata. Check the runtime pins in `packaging/tarball/requirements-runtime.txt` against `uv.lock`.
2. Run the tests and build both packages. Inspect the Debian metadata with `dpkg-deb --info` and the archive contents with `tar -tzf`, passing the appropriate file from `dist/`.
3. Test each package separately on a clean desktop. Check `wispo-asr --version`, setup, downloads, both recognition modes, non-Latin text, paragraph breaks, background launch and removal.
4. Check the README’s download URLs, filenames and Python requirements against the release. Confirm the relative links and screenshots work in the checkout and under `/opt/wispo-asr/`.

## Propose a change

Check [existing issues](https://github.com/Master-Faraz/Wispo-ASR/issues) for related work. Create a branch from `main` in your fork and open a pull request against `main`. Describe the problem, what changed and the checks you ran. Include a regression test for bug fixes when possible.

For desktop issues, include the distribution, session type, desktop, language code and installation method. For performance changes, compare the same sample, thread count and recording mode. Report recognition and insertion times separately.

Keep model files, native binaries, local settings, logs and build artifacts out of commits. Use synthetic examples in bug reports. Remove private transcripts, dictionary entries and portal tokens before sharing diagnostics.
