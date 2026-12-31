import io
import json
import wave
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from wispo import thread_benchmark as bench
from wispo.config import Config


def test_counts_include_current_and_respect_cpu_limit():
    assert bench.thread_counts(14, 4) == [1, 2, 4, 8, 12]
    assert bench.thread_counts(14, 5) == [1, 2, 4, 5, 8, 12]
    assert bench.thread_counts(6, 4) == [1, 2, 4, 6]
    assert bench.thread_counts(2, 4) == [1, 2]
    assert bench.thread_counts(1, 4) == [1]


def test_winners_follow_dictation_mode_and_prefer_fewer_threads_for_ties():
    two = bench.Result(2, 221, 215, 1.55)
    four = bench.Result(4, 219, 161, 2.42)
    eight = bench.Result(8, 210, 161, 1.55)
    results = [eight, four, two]
    assert bench.winners(results, live=True) == (four, two)
    assert bench.winners(results, live=False) == (eight, two)


def test_paced_replay_measures_full_finish_and_process_cpu_separately(monkeypatch):
    clock = SimpleNamespace(now=0, cpu=0)

    def advance(seconds):
        clock.now += seconds

    def full(audio):
        clock.cpu += 1
        advance(.25)
        return "private speech"

    def finish():
        clock.cpu += .4
        advance(.16)
        return "private speech"

    def push(frame):
        clock.cpu += len(frame) / bench.RATE

    monkeypatch.setattr(bench, "time", SimpleNamespace(
        sleep=advance, perf_counter=lambda: clock.now, process_time=lambda: clock.cpu,
    ))
    engine = Mock(threads=4)
    engine.finalize.side_effect = full
    engine.transcribe_chunk.side_effect = push
    engine.finish_stream.side_effect = finish
    monkeypatch.setattr(bench, "create_engine", lambda _: engine)
    duration = len(bench.read_wav(bench.SAMPLE_WAV)) / bench.RATE
    result = bench.measure(Config(), bench.SAMPLE_WAV)
    assert result == bench.Result(4, 250, 160, round(duration + .4, 2))
    assert clock.now == pytest.approx(duration + .25 + .16)
    engine.warmup.assert_called_once()
    assert engine.finish_stream.call_count == engine.finalize.call_count == 1
    engine.close.assert_called_once()


def test_worker_preserves_candidates_and_returns_only_metrics(monkeypatch, capsys):
    request = {"threads": 2, "language": "auto", "candidates": ["hi", "es"], "wav": str(bench.SAMPLE_WAV)}
    request["automatic_paragraphs"] = True
    monkeypatch.setattr(bench.sys, "stdin", io.StringIO(json.dumps(request)))
    measure = Mock(return_value=bench.Result(2, 123, 45, 1.25))
    monkeypatch.setattr(bench, "measure", measure)
    bench.main()
    config, path = measure.call_args.args
    assert path == bench.SAMPLE_WAV
    assert config.asr.tinyasr_language == "auto"
    assert config.asr.tinyasr_candidates == ("hi", "es")
    assert config.asr.automatic_paragraphs
    assert config.asr.threads == 2
    assert json.loads(capsys.readouterr().out) == {
        "threads": 2, "full_ms": 123, "finish_ms": 45, "cpu_seconds": 1.25,
    }


def test_reject_empty_speech_and_close_engine(monkeypatch):
    engine = Mock()
    engine.finalize.return_value = ""
    monkeypatch.setattr(bench, "create_engine", lambda _: engine)
    with pytest.raises(bench.BenchmarkError, match="No speech"):
        bench.measure(Config(), bench.SAMPLE_WAV)
    engine.close.assert_called_once()


def test_reject_invalid_or_oversized_recording_before_loading_engine(tmp_path, monkeypatch):
    create = Mock()
    monkeypatch.setattr(bench, "create_engine", create)
    clip = tmp_path / "test.wav"
    with pytest.raises(bench.BenchmarkError, match="readable"):
        bench.measure(Config(), clip)
    with wave.open(str(clip), "wb") as wav:
        wav.setparams((1, 2, 16000, 0, "NONE", ""))
        wav.writeframes(bytes(16000 * 2 * 16))
    with pytest.raises(bench.BenchmarkError, match="15 seconds"):
        bench.measure(Config(), clip)
    create.assert_not_called()


def test_trials_are_balanced_and_aggregate_per_column():
    counts = [1, 2, 4, 8]
    order = bench.trial_order(counts)
    assert len(order) == len(counts) * 5
    for i in range(0, len(order), len(counts)):
        assert sorted(order[i:i + len(counts)]) == counts
    samples = [bench.Result(2, 200, 112, 1.1), bench.Result(2, 210, 101, 1.3),
               bench.Result(2, 800, 107, 1.2)]
    assert bench.median_result(samples) == bench.Result(2, 210, 107, 1.2)
