# Contributing to Wispo ASR

[Home](README.md) · [Architecture](docs/architecture.md) · [Configuration](docs/configuration.md) · [Command line](docs/cli.md)

These instructions are for working on the Linux implementation. To use Wispo ASR without building it, follow the [installation guide](docs/linux.md).

## Set up a checkout

The reference desktop is Ubuntu 26.04 with GNOME on Wayland. The project declares Python 3.12 or later and pins 3.14 for development. Use the system interpreter matching the installed GTK bindings. Install [uv](https://docs.astral.sh/uv/) and the host dependencies.

```bash
sudo apt update
sudo apt install git python3 python3-gi python3-gi-cairo gir1.2-gtk-4.0 \
  libasound2t64 pipewire-alsa wireplumber wl-clipboard
git clone https://github.com/Master-Faraz/Wispo-ASR.git
cd Wispo-ASR
uv sync --locked --python /usr/bin/python3
uv run wispo-asr --version
```

A checkout can run the CLI help and most unit tests without model downloads. For dictation, use the [keyboard and portal checks](docs/linux.md#launch-and-grant-access) and prepare the native runtime.

## Build the speech engine

Release packages already contain the runtime. For a clean source checkout, the build script needs Git, a system linker and a Rust compiler with 2024 edition support. The reference build uses rustc 1.93. These steps are only needed when building the native library.

```bash
sudo apt install build-essential rustc
bash scripts/build_tinyasr.sh
```

The script fetches a pinned upstream revision, compiles its C API and places `libtinyasr.so` and `TinyASR-LICENSE` in `native/build/`. It does not download speech models. Reuse those files for application-only changes. Rebuild when changing the native revision or compiler flags.

## Run and test

```bash
uv run wispo-asr
```

Follow the [first-run guide](README.md#try-your-first-dictation) to choose a language. A source launch registers a per-user launcher and icons. It shares the desktop service, settings, models and logs with an installed package. Quit an existing instance first if you want to exercise the checkout's code.

For the complete test suite, download English and the automatic language detector. This leaves your chosen language unchanged. Run the following from the repository root.

```bash
uv run wispo-asr download en auto
uv run pytest -q -rs
uv run pytest -q tests/test_tinyasr.py tests/test_setup_flow.py
uv run wispo-asr benchmark --tinyasr-language en --wav src/wispo/assets/library.wav
uv run wispo-asr benchmark --tinyasr-language en --wav src/wispo/assets/library.wav --stream
```

The HUD test uses GTK. In a shell without a display, use `uv run pytest -q -rs -k 'not hud'` or run the suite under a virtual display. Native tests can skip when the library, English pack, voice detector or TinyLID is missing. Review the skipped-test summary.

For a fresh profile, run the following in a separate shell. The temporary XDG directories isolate Wispo's preferences, model downloads, launcher and state. They still use the same desktop bus, input devices and clipboard. Quit the regular instance first.

```bash
profile=$(mktemp -d)
echo "$profile"
export XDG_CONFIG_HOME="$profile/config"
export XDG_DATA_HOME="$profile/data"
export XDG_STATE_HOME="$profile/state"
export XDG_CACHE_HOME="$profile/cache"
uv run wispo-asr
```

Exit that shell to return to your usual profile. Remove the printed temporary directory once you have finished reviewing its contents.

## Build release packages

In an existing checkout with a current native runtime, the normal release commands are short. The packaging script needs `uv`, `dpkg-deb`, system Python with Pillow, tar and SHA-256 utilities. On Ubuntu, `sudo apt install dpkg-dev python3-pil` supplies the Debian build tools and Pillow. The build downloads pinned Python wheels, so run it with network access.

```bash
bash scripts/package.sh
(cd dist && sha256sum --check SHA256SUMS)
```

The script builds the native runtime if either required native file is missing or `scripts/build_tinyasr.sh` is newer than the library. Keep the timestamps intact so changes to the runtime build are picked up.

| Output for 1.0.0 | Contents |
| --- | --- |
| `dist/wispo-asr_1.0.0_amd64.deb` | APT-installable package using system Python dependencies |
| `dist/wispo-asr-1.0.0-linux-x86_64.tar.gz` | Runtime, pinned wheels for the build host's Python minor version, installer and uninstaller |
| `dist/SHA256SUMS` | Digests of both artifacts, relative to `dist/` |

Rebuilding replaces matching files and the checksum manifest. Archive any earlier manifest you want to keep. Both packages include the README, guides, sample configuration, sample audio and native runtime license. Language packs are downloaded separately by the user.

### Release checks

1. Keep `pyproject.toml`, `src/wispo/__init__.py` and `packaging/deb/control` aligned. Run `uv lock` after changing project metadata. Keep the pinned versions in `packaging/tarball/requirements-runtime.txt` aligned with `uv.lock`.
2. Run the tests, build both packages and check that **both** files verify. Inspect the results with `dpkg-deb --info dist/wispo-asr_1.0.0_amd64.deb` and `tar -tzf dist/wispo-asr-1.0.0-linux-x86_64.tar.gz`, substituting the new version when appropriate.
3. Test each package on a clean desktop separately. Check setup, first download, live and on-release dictation, a non-Latin phrase, a paragraph break, background launch, quit and removal.
4. Compare the installed `wispo-asr --version` with the expected version. Confirm that the README links work from `/opt/wispo-asr/`. Distribute both artifacts with the matching manifest.

## Propose a change

Check [existing issues](https://github.com/Master-Faraz/Wispo-ASR/issues) for related work. For a code change, fork the repository, create a branch from `main` and open a pull request against `main`. Include a regression test for bug fixes when possible. For documentation changes, check relative links from both the repository and the packaged README.

Describe the problem, the behavior after the change and the checks you ran. For desktop issues, include your distribution, session type, desktop, language code and installation method. For performance changes, compare the same sample, CPU thread count and recording mode. Distinguish recognition time from insertion time.

Keep model files, native binaries, local settings, logs and build artifacts out of commits. Use synthetic examples in bug reports. Remove private transcripts, personal dictionary entries and portal tokens before sharing diagnostics.
