# Contributing to Wispo ASR

[Home](README.md) · [Architecture](docs/architecture.md) · [Configuration](docs/configuration.md) · [Command line](docs/cli.md)

For a packaged installation, see [Install on Linux](README.md#install-on-linux). The steps below are for building and testing the Linux app on Ubuntu 26.04 with GNOME on Wayland.

## Repository map

Start with the [architecture diagram](docs/architecture.md#component-map) to find the owner of a behavior. The [execution flow](docs/execution-flow.md) traces the actual calls and links symptoms to tests.

| Path | What to look for |
| --- | --- |
| `src/wispo/__main__.py`, `cli.py`, `service.py` | Entry point, command selection, desktop session and listener loop |
| `src/wispo/application.py` | One recording, including the transition from audio frames to final text |
| `src/wispo/hotkey/`, `audio/`, `asr/` | Linux key events, microphone input and the TinyASR library interface |
| `src/wispo/processing/`, `injection/` | Formatting, dictionary rules and delivery to the editor |
| `src/wispo/settings.py`, `setup_flow.py`, `hud.py`, `assets/` | GTK controls, onboarding, floating preview, styles, icons and sample WAV |
| `tests/` | Unit tests, simulated desktop interactions and optional native recognition tests |
| `scripts/`, `packaging/` | Native build, package assembly, launchers, installers and removal |
| `docs/`, `public/` | User and developer guides and the README screenshots |
| `.github/` | Linux checks, issue forms and pull request template |

## Set up a checkout

Install [uv](https://docs.astral.sh/uv/) first. CI uses uv 0.14.0. Wispo requires Python 3.12 or later. This checkout pins Python 3.14 for development. Use the system interpreter so the GTK bindings match Python.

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

The GitHub workflow runs Ruff, shell syntax checks and pytest on Ubuntu 24.04 and 26.04. It uses each runner’s system Python for GTK and a virtual display for the UI tests. Native recognition tests skip when their library or models are absent. To run the same lint checks locally, use `uvx ruff@0.17.8 check src tests scripts`. For a local test run without model downloads, use `uv run pytest -q -rs`.

For native coverage, build the engine and run these commands from the repository root. The download prepares English, the shared voice detector and TinyLID for the native tests. Your selected language stays unchanged.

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

The script rebuilds TinyASR if either native file is missing or the native build script is newer than the library. It replaces matching files in `dist/`. For version 1.0.1 it produces the following files.

| Output | Contents |
| --- | --- |
| `wispo-asr_1.0.1_amd64.deb` | APT package using system Python dependencies |
| `wispo-asr-1.0.1-linux-x86_64.tar.gz` | Application, Python wheels, installer and uninstaller |
| `SHA256SUMS` | Digests of both packages |

Both formats include the CPU runtime and license, documentation, screenshots, sample configuration and sample WAV. Speech packs stay outside the packages.

### Publish a GitHub release

Pushing to `main` runs the tests. Pushing a new stable tag such as `v1.0.2` **publishes a release**. Complete the [release checks](#release-checks) before pushing the tag.

1. Merge the version changes and the [Release workflow](https://github.com/Master-Faraz/Wispo-ASR/blob/main/.github/workflows/release.yml) into `main`. Wait for both Ubuntu test jobs to pass.
2. Check out the exact commit to release. Confirm that the tag matches the application version and that the tag does not already exist.
3. Create and push just that tag. For example, for version 1.0.2 run `git tag v1.0.2` followed by `git push origin v1.0.2`.
4. Watch **Actions → Release**. The workflow tests the tagged commit on both Ubuntu versions, builds TinyASR and the packages on Ubuntu 26.04, then publishes the Debian package, Linux archive and `SHA256SUMS` with generated release notes.

**If the tag already exists without a release**, open **Actions → Release → Run workflow**. Select `main` as the workflow branch and enter the existing tag, for example `v1.0.1`. This also works for tags created before the workflow was added. The build uses the tagged source. Leave the existing tag in place.

If an upload fails, check GitHub Releases for a partial draft before retrying. The workflow does not overwrite published releases.

### Build locally from a release tag

Use a fresh checkout of the intended tag for published packages. This keeps local edits, ignored native libraries and experimental files out of the release. After creating the tag for the version in `pyproject.toml`, run the following from the repository root.

```bash
version=$(python3 -c 'import tomllib; print(tomllib.load(open("pyproject.toml", "rb"))["project"]["version"])')
release_dir=$(mktemp -d)
git clone --branch "v$version" --single-branch . "$release_dir/source" &&
  (cd "$release_dir/source" && git describe --tags --exact-match && bash scripts/package.sh)
```

Use the outputs in `$release_dir/source/dist/` for that tag. Check the version printed by the build against the tag before uploading. For a correction after publication, create a new patch release and keep the existing tag intact.

### Release checks

1. Align the versions in `pyproject.toml`, `src/wispo/__init__.py` and `packaging/deb/control`. Run `uv lock` after changing project metadata. Check the runtime pins in `packaging/tarball/requirements-runtime.txt` against `uv.lock`.
2. Run the tests and build both packages. Inspect the Debian metadata with `dpkg-deb --info` and the archive contents with `tar -tzf`, passing the appropriate file from `dist/`.
3. Test each package separately on a clean desktop. Check `wispo-asr --version`, setup, downloads, both recognition modes, non-Latin text, paragraph breaks, background launch and removal.
4. Check the README’s download URLs, filenames and Python requirements against the release. Confirm the relative links and screenshots work in the checkout and under `/opt/wispo-asr/`.

## Propose a change

For sensitive reports, use the [private reporting instructions](SECURITY.md). For other changes, check [existing issues](https://github.com/Master-Faraz/Wispo-ASR/issues) for related work. Create a branch from `main` in your fork and open a pull request against `main`. Describe the problem, what changed and the checks you ran. Include a regression test for bug fixes when possible.

For desktop issues, include the distribution, session type, desktop, language code and installation method. For performance changes, compare the same sample, thread count and recording mode. Report recognition and insertion times separately.

Keep model files, native binaries, local settings, logs and build artifacts out of commits. Use synthetic examples in bug reports. Remove private transcripts, dictionary entries and portal tokens before sharing diagnostics.
