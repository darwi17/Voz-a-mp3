import re, subprocess, datetime
import numpy as np, soundfile as sf
from shared.core import env

class UserError(Exception):
    """Error del usuario: no se reintenta."""

def ffmpeg(*args):
    p = subprocess.run(["ffmpeg", "-y", "-v", "error", *map(str, args)], capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError(p.stderr[-400:])

def prepare_sample(src, dst):
    raw = dst.with_suffix(".raw.wav")
    try:
        try:
            ffmpeg("-i", src, "-ac", 1, "-ar", 22050, raw)
        except RuntimeError:
            raise UserError("No se pudo leer el audio. ¿El archivo está dañado?")
        x, sr = sf.read(raw)
        if len(x) < sr:
            raise UserError("El audio es demasiado corto.")
        if np.mean(np.abs(x) > 0.99) > 0.001:
            raise UserError("El audio está saturado. Graba más lejos del micrófono.")
        n = sr // 20
        rms = np.sqrt(np.mean(x[:len(x) // n * n].reshape(-1, n) ** 2, axis=1)) + 1e-9
        loud, floor = np.percentile(rms, [95, 5])
        if 20 * np.log10(loud / floor) < 15:
            raise UserError("Hay demasiado ruido de fondo (deja también pequeñas pausas al hablar).")
        trim = "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.1"
        ffmpeg("-i", raw, "-af", f"highpass=f=70,afftdn=nf=-25,{trim},areverse,{trim},areverse,"
               "loudnorm=I=-20:TP=-2", "-ar", 22050, dst)
        seconds = sf.info(dst).duration
        minimum = env("MIN_SAMPLE_SECONDS", 6)
        if seconds < minimum:
            raise UserError(f"Solo hay {seconds:.1f} s útiles; se necesitan al menos {minimum}.")
        return seconds
    finally:
        raw.unlink(missing_ok=True)

def split_text(text, limit=200):
    """Devuelve [(bloque, pausa_en_segundos)]."""
    out = []
    for paragraph in filter(str.strip, re.split(r"\n+", text)):
        block = ""
        for s in re.split(r"(?<=[.!?…;:])\s+", paragraph.strip()):
            while len(s) > limit:
                cut = max(s.rfind(", ", 0, limit) + 1, 0) or s.rfind(" ", 0, limit)
                cut = cut if cut > 0 else limit
                if block:
                    out.append((block, 0.3)); block = ""
                out.append((s[:cut].strip(), 0.15))
                s = s[cut:].strip()
            if block and len(block) + len(s) + 1 > limit:
                out.append((block, 0.3)); block = ""
            block = f"{block} {s}".strip()
        if block:
            out.append((block, 0.7))
    return out

def export_mp3(chunks, sr, dst, title):
    parts = []
    for wav, pause in chunks:
        wav = np.array(wav, dtype=np.float32)
        n = min(int(sr * 0.01), len(wav) // 2)
        if n:
            ramp = np.linspace(0, 1, n, dtype=np.float32)
            wav[:n] *= ramp
            wav[len(wav) - n:] *= ramp[::-1]
        parts += [wav, np.zeros(int(sr * pause), np.float32)]
    tmp = dst.with_suffix(".tmp.wav")
    sf.write(tmp, np.concatenate(parts), sr, subtype="FLOAT")
    try:
        ffmpeg("-i", tmp, "-af", "deesser=i=0.3,acompressor=threshold=-18dB:ratio=2:attack=10:release=150,"
               "loudnorm=I=-16:TP=-1.5:LRA=11", "-map_metadata", "-1", "-ar", 44100,
               "-c:a", "libmp3lame", "-b:a", env("MP3_BITRATE", "192k"), "-metadata", f"title={title}",
               "-metadata", f"date={datetime.date.today()}", dst)
    finally:
        tmp.unlink(missing_ok=True)
