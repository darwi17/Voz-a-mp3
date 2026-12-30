import shutil
import subprocess

import numpy as np
import pytest
import soundfile as sf

from workers.audio import dsp


pytestmark = pytest.mark.skipif(
    shutil.which("ffmpeg") is None,
    reason="Estas pruebas de audio requieren ffmpeg.",
)


def test_split_text_keeps_paragraph_pauses_and_limits():
    blocks = dsp.split_text("Primera frase. Segunda frase.\n\n" + "palabra " * 60, limit=40)

    assert blocks[0] == ("Primera frase. Segunda frase.", 0.7)
    assert blocks[-1][1] == 0.7
    assert all(len(text) <= 40 for text, _ in blocks)


def test_prepare_sample_normalizes_audio_and_rejects_short_sample(tmp_path):
    sample_rate = 44100
    duration = 10
    time = np.arange(sample_rate * duration) / sample_rate
    active = ((time % 1.0) < 0.75) & (time > 0.2) & (time < 9.7)
    audio = np.where(active, 0.12 * np.sin(2 * np.pi * 220 * time), 0.0001)
    source = tmp_path / "sample.wav"
    prepared = tmp_path / "prepared.wav"
    sf.write(source, np.column_stack((audio, audio * 0.9)), sample_rate)

    seconds = dsp.prepare_sample(source, prepared)
    assert 6 <= seconds < duration
    assert sf.info(prepared).samplerate == 22050
    assert sf.info(prepared).channels == 1

    short = tmp_path / "short.wav"
    sf.write(short, np.zeros(sample_rate // 2), sample_rate)
    with pytest.raises(dsp.UserError, match="demasiado corto"):
        dsp.prepare_sample(short, tmp_path / "short-prepared.wav")


def test_export_mp3_fades_chunk_edges_and_inserts_pause(tmp_path, monkeypatch):
    captured = {}

    def capture_wav(path, audio, sample_rate, subtype):
        captured["audio"] = audio.copy()
        captured["sample_rate"] = sample_rate
        path.write_bytes(b"temporary")

    monkeypatch.setattr(dsp.sf, "write", capture_wav)
    monkeypatch.setattr(dsp, "ffmpeg", lambda *args: None)
    first = np.full(200, 0.2, dtype=np.float32)
    second = np.full(200, 0.2, dtype=np.float32)

    dsp.export_mp3([(first, 0.02), (second, 0)], 1000, tmp_path / "joined.mp3", "Prueba")

    joined = captured["audio"]
    assert captured["sample_rate"] == 1000
    assert joined[0] == 0
    assert joined[199] == 0
    assert np.all(joined[200:220] == 0)
    assert joined[220] == 0
    assert joined[-1] == 0


def test_export_mp3_creates_mpeg_audio(tmp_path):
    sample_rate = 24000
    time = np.arange(sample_rate) / sample_rate
    samples = 0.15 * np.sin(2 * np.pi * 440 * time)
    output = tmp_path / "audio.mp3"

    dsp.export_mp3([(samples, 0)], sample_rate, output, "Prueba")

    probe = subprocess.run(
        [
            "ffprobe", "-v", "error", "-select_streams", "a:0",
            "-show_entries", "stream=codec_name,sample_rate:format_tags=title,date,artist,comment",
            "-of", "default=noprint_wrappers=1", str(output),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    assert "codec_name=mp3" in probe.stdout
    assert "sample_rate=44100" in probe.stdout
    assert "TAG:title=Prueba" in probe.stdout
    assert "TAG:artist=" not in probe.stdout
    assert "TAG:comment=" not in probe.stdout
