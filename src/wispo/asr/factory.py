"""Select the inference engine and device together for startup and hot reload."""

from wispo.asr.base import ASREngine
from wispo.asr.device import DeviceInfo, select_device
from wispo.asr.tinyasr import TinyASREngine
from wispo.asr.whisper_cpp import WhisperCppEngine
from wispo.config import Config


def create_engine(config: Config, device: DeviceInfo | None = None) -> tuple[ASREngine, DeviceInfo]:
    asr = config.asr
    path = config.resolve(asr.model_path)
    if asr.backend == "tinyasr":
        # Never inherit a GPU device from the previously active Whisper model.
        tiny = TinyASREngine(
            path, asr.threads, language=asr.tinyasr_language, candidates=asr.tinyasr_candidates
        )
        return tiny, select_device(asr.effective_device)
    if asr.backend != "whisper_cpp":
        raise ValueError(f"Unsupported ASR backend: {asr.backend}")
    device = device or select_device(asr.device)
    engine = WhisperCppEngine(
        model_path=path,
        use_gpu=device.use_gpu,
        gpu_device=asr.gpu_device,
        threads=asr.threads,
        language=asr.language,
    )
    return engine, device
