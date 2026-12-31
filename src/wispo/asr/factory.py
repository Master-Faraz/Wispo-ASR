"""Create the local CPU recognizer without loading weights until start()."""

from wispo.asr.tinyasr import TinyASREngine
from wispo.config import Config
from wispo.models import language_file
from wispo.paths import model_dir


def create_engine(config: Config) -> TinyASREngine:
    asr = config.asr
    return TinyASREngine(
        model_dir() / language_file(asr.tinyasr_language),
        asr.threads,
        language=asr.tinyasr_language,
        candidates=asr.tinyasr_candidates,
        automatic_paragraphs=asr.automatic_paragraphs,
    )
