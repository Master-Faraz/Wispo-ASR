"""Wispo ASR settings. Language codes determine the installed recognition pack."""

from __future__ import annotations

import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path

import yaml

from wispo.asr.packs import LANGUAGES
from wispo.models import tinypar_installed
from wispo.paths import config_dir


def project_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "pyproject.toml").is_file():
            return parent
    return Path.cwd()


def config_path() -> Path:
    return config_dir() / "wispo.yaml"


@dataclass(frozen=True)
class AudioConfig:
    sample_rate: int = 16000
    channels: int = 1
    device: str = "auto"
    # VAD looks at short fixed frames. 30 ms is long enough for a stable RMS
    # reading and short enough that the start of a word is not delayed much.
    frame_ms: int = 30


@dataclass(frozen=True)
class AsrConfig:
    threads: int = 4
    tinyasr_language: str = "en"
    tinyasr_candidates: tuple[str, ...] = ()
    automatic_paragraphs: bool = True

    @property
    def use_tinypar(self) -> bool:
        """Keep the preference while a first-run download is still pending."""
        return self.automatic_paragraphs and tinypar_installed()

    def __post_init__(self) -> None:
        if self.tinyasr_language != "auto" and self.tinyasr_language not in LANGUAGES:
            raise ValueError(f"Unknown TinyASR language: {self.tinyasr_language}")
        if any(code not in LANGUAGES for code in self.tinyasr_candidates):
            raise ValueError("Unknown automatic detection candidate")
        if type(self.threads) is not int or self.threads < 1:
            raise ValueError("threads must be a positive integer")
        if not isinstance(self.automatic_paragraphs, bool):
            raise ValueError("automatic_paragraphs must be a boolean")


@dataclass(frozen=True)
class StreamingConfig:
    tinyasr_live: bool = True
    preview: bool = True
    smart_formatting: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.smart_formatting, bool):
            raise ValueError("smart_formatting must be a boolean")


@dataclass(frozen=True)
class VadConfig:
    # Absolute RMS floor. Speech quieter than this is treated as silence
    # even if the room tone drifts.
    rms_threshold: float = 0.015
    # Speech must also be this many times louder than the learned noise floor.
    noise_multiplier: float = 4.0
    # Keep the utterance open briefly after the voice drops, so the end of
    # the last word is not cut off.
    hangover_ms: int = 700
    # Audio kept before the VAD flips to speech. The first consonant often
    # arrives in the frame that crosses the threshold.
    preroll_ms: int = 300
    highpass_hz: float = 100.0
    filter_pauses: bool = False


@dataclass(frozen=True)
class DictionaryEntry:
    phrase: str
    replacement: str
    enabled: bool = True


@dataclass(frozen=True)
class HotkeyConfig:
    # Each name must be held at once. Left and right Ctrl both count as ctrl.
    keys: tuple[str, ...] = ("ctrl", "super")


@dataclass(frozen=True)
class Config:
    audio: AudioConfig = AudioConfig()
    asr: AsrConfig = AsrConfig()
    streaming: StreamingConfig = StreamingConfig()
    vad: VadConfig = VadConfig()
    dictionary: tuple[DictionaryEntry, ...] = ()
    hotkey: HotkeyConfig = HotkeyConfig()
    theme: str = "light"
    setup_complete: bool = True

    def __post_init__(self) -> None:
        if not isinstance(self.setup_complete, bool):
            raise ValueError("setup_complete must be a boolean")
        if self.theme not in ("light", "dark", "system"):
            raise ValueError("theme must be light, dark or system")


def _section(data: dict, name: str, cls):
    raw = data.get(name) or {}
    if not isinstance(raw, dict):
        raise TypeError(f"{name} must be a mapping")
    # Ignore obsolete tuning fields only when an older file is explicitly supplied.
    if cls is AsrConfig:
        retired = {"backend", "model", "model_path", "device", "quantization", "language", "gpu_device"}
        raw = {key: value for key, value in raw.items() if key not in retired}
    if cls is StreamingConfig:
        raw = {key: value for key, value in raw.items() if key not in {"chunk_ms", "overlap_ms", "length_ms"}}
    known = set(cls.__dataclass_fields__)
    unknown = set(raw) - known
    if unknown:
        raise ValueError(f"unknown {name} settings: {', '.join(sorted(unknown))}")
    if cls is AsrConfig and "tinyasr_candidates" in raw:
        candidates = raw["tinyasr_candidates"]
        if not isinstance(candidates, list) or not all(isinstance(c, str) for c in candidates):
            raise ValueError("tinyasr_candidates must be a list of language codes")
        raw = {**raw, "tinyasr_candidates": tuple(candidates)}
    return cls(**raw)


def load_config(path: Path | None = None) -> Config:
    if path is None:
        path = config_path()
        if not path.is_file():
            return Config()
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise TypeError(f"{path} must contain a mapping")
    audio = _section(data, "audio", AudioConfig)
    if audio.sample_rate != 16000 or audio.channels != 1:
        raise ValueError("TinyASR requires 16 kHz mono audio")
    return Config(
        audio=audio,
        asr=_section(data, "asr", AsrConfig),
        streaming=_section(data, "streaming", StreamingConfig),
        vad=_section(data, "vad", VadConfig),
        dictionary=_dictionary(data),
        hotkey=_hotkey(data),
        theme=data.get("theme", "light"),
        setup_complete=data.get("setup_complete", True),
    )


def save_user_settings(config: Config) -> None:
    """Replace settings atomically with a private file, including the dictionary."""
    path = config_path()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as work:
        temp = Path(work) / path.name
        temp.write_text(yaml.safe_dump(asdict(config), sort_keys=False, allow_unicode=True), encoding="utf-8")
        temp.chmod(0o600)
        temp.replace(path)


def _hotkey(data: dict) -> HotkeyConfig:
    raw = data.get("hotkey") or {}
    if not raw:
        return HotkeyConfig()
    if not isinstance(raw, dict):
        raise TypeError("hotkey must be a mapping")
    unknown = set(raw) - {"keys"}
    if unknown:
        raise ValueError(f"unknown hotkey settings: {', '.join(sorted(unknown))}")
    keys = raw.get("keys") or ["ctrl", "super"]
    if isinstance(keys, str):
        keys = [part.strip() for part in keys.replace("+", " ").split() if part.strip()]
    if not isinstance(keys, list) or not keys:
        raise TypeError("hotkey.keys must be a list of key names")
    names = tuple(str(key).lower() for key in keys)
    from wispo.hotkey.linux import codes_for

    for name in names:
        codes_for(name)
    return HotkeyConfig(names)


def _dictionary(data: dict) -> tuple[DictionaryEntry, ...]:
    raw = data.get("dictionary") or []
    if not isinstance(raw, list):
        raise TypeError("dictionary must be a list")
    entries: list[DictionaryEntry] = []
    for item in raw:
        if not isinstance(item, dict):
            raise TypeError("dictionary entries must be mappings")
        unknown = set(item) - {"phrase", "replacement", "enabled"}
        if unknown:
            raise ValueError(f"unknown dictionary settings: {', '.join(sorted(unknown))}")
        if "phrase" not in item or "replacement" not in item:
            raise ValueError("dictionary entries need phrase and replacement")
        entries.append(
            DictionaryEntry(
                phrase=str(item["phrase"]),
                replacement=str(item["replacement"]),
                enabled=bool(item.get("enabled", True)),
            )
        )
    return tuple(entries)
